#!/usr/bin/env python3
"""Examen final G2 · F1: conciliación de K1 y K2 entre cálculo independiente (Python), SQL y tablero."""
import argparse
import csv
import datetime as dt
from collections import defaultdict
from decimal import Decimal

from google.cloud import bigquery

P, CUR, BI, CTL = "ine-alicorp", "g2_pc4val_curated", "g2_pc4val_bi", "g2_final_control"
CORTES = ["C1_L1", "C2_L2"]
TOL = Decimal("0.01")
SALIDA = "evidencias/final/F1_conciliacion.csv"


def consulta(c, sql, **params):
    tipos = [bigquery.ArrayQueryParameter(k, "STRING", v) if isinstance(v, list)
             else bigquery.ScalarQueryParameter(k, "STRING", v) for k, v in params.items()]
    job = c.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=tipos))
    return list(job.result()), job.job_id


def independiente(c, corte):
    e, j1 = consulta(c, f"SELECT FORMAT_DATE('%Y-%m', mes) AS mes, moneda, monto_real "
                        f"FROM `{P}.{CUR}.fact_ejecucion` WHERE corte_id = @corte_p", corte_p=corte)
    a, j2 = consulta(c, f"SELECT FORMAT_DATE('%Y-%m', mes) AS mes, moneda, importe "
                        f"FROM `{P}.{CUR}.fact_ajuste` WHERE corte_id = @corte_p", corte_p=corte)
    bruto, ajustes = defaultdict(Decimal), defaultdict(Decimal)
    for r in e:
        bruto[(r.mes, r.moneda)] += Decimal(r.monto_real)
    for r in a:
        ajustes[(r.mes, r.moneda)] += Decimal(r.importe)
    res = {k: {"K1": v, "K2": v - ajustes.get(k, Decimal(0))} for k, v in bruto.items()}
    return res, f"{j1};{j2}", len(e), len(a)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tablero-k1", type=Decimal, help="Bruto de marzo 2026 (PEN) leído en Resumen BI")
    ap.add_argument("--tablero-k2", type=Decimal, help="Neto de marzo 2026 (PEN) leído en Resumen BI")
    a = ap.parse_args()
    c = bigquery.Client(project=P)

    sql_rows, job_sql = consulta(c, f"SELECT corte_id, FORMAT_DATE('%Y-%m', mes) AS mes, moneda, "
                                    f"k1_ejecucion_bruta, k2_ejecucion_neta FROM `{P}.{BI}.v_kpi_historial` "
                                    f"WHERE corte_id IN UNNEST(@cortes)", cortes=CORTES)
    sql = {(r.corte_id, r.mes, r.moneda): {"K1": Decimal(r.k1_ejecucion_bruta), "K2": Decimal(r.k2_ejecucion_neta)}
           for r in sql_rows}
    tablero = {("C2_L2", "2026-03", "PEN"): {"K1": a.tablero_k1, "K2": a.tablero_k2}}

    filas = []
    for corte in CORTES:
        ind, jobs_ind, n_e, n_a = independiente(c, corte)
        print(f"{corte}: cálculo independiente sobre {n_e} filas de ejecución y {n_a} de ajustes (jobs {jobs_ind})")
        for (mes, moneda), kpis in sorted(ind.items()):
            for kpi, v_py in kpis.items():
                v_sql = sql.get((corte, mes, moneda), {}).get(kpi)
                v_tab = tablero.get((corte, mes, moneda), {}).get(kpi)
                d1 = abs(v_py - v_sql) if v_sql is not None else None
                d2 = abs(v_sql - v_tab) if (v_sql is not None and v_tab is not None) else None
                ok = d1 is not None and d1 <= TOL and (d2 is None or d2 <= TOL)
                filas.append({"corte": corte, "mes": mes, "moneda": moneda, "kpi": kpi,
                              "python": str(v_py), "sql": str(v_sql), "tablero": "" if v_tab is None else str(v_tab),
                              "dif_python_sql": "" if d1 is None else str(d1), "dif_sql_tablero": "" if d2 is None else str(d2),
                              "tolerancia": str(TOL), "estado": "CONCILIA" if ok else "NO_CONCILIA",
                              "jobs": f"{jobs_ind};{job_sql}", "ts": dt.datetime.now(dt.timezone.utc).isoformat()})

    k2 = {(f["corte"], f["mes"], f["moneda"]): Decimal(f["python"]) for f in filas if f["kpi"] == "K2"}
    for (corte, mes, moneda), v in sorted(k2.items()):
        if corte == "C2_L2":
            previo = k2.get(("C1_L1", mes, moneda))
            if previo is not None:
                cambio = v - previo
                tipo = "CONTROL (sin cambio esperado)" if mes == "2026-01" else "CORRECCION C1->C2"
                print(f"K2 {mes} {moneda}: C1_L1={previo}  C2_L2={v}  cambio={cambio}  [{tipo}]")

    with open(SALIDA, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)
    esquema = [bigquery.SchemaField(k, "STRING") for k in filas[0].keys()]
    c.load_table_from_json(filas, f"{P}.{CTL}.conciliacion_f1",
                           job_config=bigquery.LoadJobConfig(schema=esquema, write_disposition="WRITE_TRUNCATE")).result()

    print(f"\n{'corte':6} {'mes':7} {'mon':3} {'kpi':3} {'python':>12} {'sql':>12} {'tablero':>12} estado")
    for f in filas:
        print(f"{f['corte']:6} {f['mes']:7} {f['moneda']:3} {f['kpi']:3} {f['python']:>12} {f['sql']:>12} "
              f"{f['tablero']:>12} {f['estado']}")
    print(f"\nGuardado en {SALIDA} y en {P}.{CTL}.conciliacion_f1")


if __name__ == "__main__":
    main()
