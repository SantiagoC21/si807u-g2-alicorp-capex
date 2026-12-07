"""Levantamiento de observaciones PC3 (Grupo 2): reproduce jobs en BigQuery y los compara con el cálculo independiente.

No modifica datos: solo ejecuta consultas de lectura (sin caché) sobre los cortes ya publicados y escribe CSV en
evidencias/reproduccion/<motor>/. No carga nada en los datasets de control, para no mezclar estas consultas con las
bitácoras de la ejecución principal ni de la repetición demo.

Uso en Cloud Shell (desde la carpeta pc3_g2_capex, con el entorno .venv activo):
    python3 -u orquestador/reproduccion.py --proyecto ine-alicorp
Prueba local de la lógica (no es evidencia en la nube):
    python3 orquestador/reproduccion.py --motor duckdb
"""
import argparse
import csv
import datetime as dt
import sys
from decimal import Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "orquestador"))
sys.path.insert(0, str(RAIZ / "independiente"))
from pc3 import Espacio, crear_motor  # noqa: E402
import calc_anexo_e  # noqa: E402
import calc_propio  # noqa: E402

CENT = Decimal("0.01")
TOL_RAZON = Decimal("0.0001")  # misma tolerancia fijada para P6
SALIDA_REL = Path("evidencias") / "reproduccion"


def d(x):
    return Decimal(str(x)) if x is not None else None


def ultimo_job(esp):
    return esp._pend["jobs"][-1]["job_id"] if esp._pend["jobs"] else ""


def escribir(ruta, cab, filas):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cab)
        w.writerows(filas)


def anexoe(motor, intento):
    esp = Espacio(motor, "anexoe", RAIZ / SALIDA_REL)
    esp.ctx.update({"lote": "REPRO", "intento": intento})
    obs = esp.consultar("SELECT corte_id, periodo, k1_bruto, devuelto, k2_neto FROM {bi}.v_k_historial "
                        "ORDER BY corte_id, periodo", "anexoe_v_k_historial.csv", paso="repro_k_historial", cache=False)
    job = ultimo_job(esp)
    esperado = calc_anexo_e.calcular()["cortes"]
    o = {(r["corte_id"], r["periodo"]): r for r in obs}
    filas, n_ok, n = [], 0, 0
    for corte, meses in esperado.items():
        for per, x in meses.items():
            for medida in ("k1_bruto", "devuelto", "k2_neto"):
                vi = d(x[medida]).quantize(CENT)
                vb = d(o[(corte, per)][medida]).quantize(CENT) if (corte, per) in o else None
                ok = vb is not None and vi == vb
                n += 1
                n_ok += ok
                filas.append(["anexoe", corte, per, medida, vi, vb, "0,00 (al centavo)", "SI" if ok else "NO", job])
    extra = sorted(set(o) - {(c, p) for c, m in esperado.items() for p in m})
    return filas, n_ok, n, extra, job


def propio(motor, intento):
    esp = Espacio(motor, "propio", RAIZ / SALIDA_REL)
    esp.ctx.update({"lote": "REPRO", "intento": intento})
    obs = esp.consultar("SELECT corte_id, periodo, moneda, k2_ejecucion_neta, k3_num_neto_acum, k3_den_pb_acum, "
                        "k3_avance_acum FROM {bi}.v_kpi_mensual ORDER BY moneda, periodo",
                        "propio_v_kpi_mensual.csv", paso="repro_kpi_mensual", cache=False)
    job = ultimo_job(esp)
    corte = obs[0]["corte_id"] if obs else None
    esperado = calc_propio.calcular("propio")["cortes"][corte] if corte else {}
    o = {(r["periodo"], r["moneda"]): r for r in obs}
    filas, n_ok, n = [], 0, 0
    for (per, mon), x in sorted(esperado.items()):
        for medida in ("k2_ejecucion_neta", "k3_avance_acum"):
            r = o.get((per, mon))
            if medida == "k2_ejecucion_neta":
                vi = d(x[medida]).quantize(CENT)
                vb = d(r[medida]).quantize(CENT) if r else None
                ok, tol = vb is not None and vi == vb, "0,00 (al centavo)"
            else:
                vi = d(x[medida]).quantize(Decimal("0.000001"))
                vb = d(r[medida]).quantize(Decimal("0.000001")) if r and r[medida] is not None else None
                ok, tol = vb is not None and abs(vi - vb) <= TOL_RAZON, "0,0001"
            n += 1
            n_ok += ok
            filas.append(["propio", corte, f"{per} {mon}", medida, vi, vb, tol, "SI" if ok else "NO", job])
    # Observación 1: OI con PB acumulado cero (K3 indefinido a nivel de OI) en el corte publicado.
    pb0 = esp.consultar(
        "WITH p AS (SELECT corte_id FROM {curated}.corte_publicado), "
        "pb AS (SELECT b.oi, b.moneda, SUM(b.monto_pb) AS pb FROM {curated}.fact_pb b JOIN p ON b.corte_id = p.corte_id "
        "       WHERE NOT b.es_carry AND b.nro_mes <= 5 GROUP BY b.oi, b.moneda), "
        "re AS (SELECT f.oi, f.moneda, SUM(f.monto_real) AS real_bruto FROM {curated}.fact_ejecucion f "
        "       JOIN p ON f.corte_id = p.corte_id GROUP BY f.oi, f.moneda) "
        "SELECT re.oi, re.moneda, re.real_bruto AS real_ene_may, IFNULL(pb.pb, 0) AS pb_ene_may "
        "FROM re LEFT JOIN pb ON pb.oi = re.oi AND pb.moneda = re.moneda "
        "WHERE IFNULL(pb.pb, 0) = 0 ORDER BY re.oi",
        "propio_oi_pb_cero.csv", paso="repro_pb_cero", cache=False)
    return filas, n_ok, n, corte, job, pb0, ultimo_job(esp)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--motor", choices=["bigquery", "duckdb"], default="bigquery")
    ap.add_argument("--proyecto", help="ID del proyecto de Google Cloud")
    ap.add_argument("--duckdb", default=str(RAIZ / "evidencias" / "duckdb" / "contraste_local.duckdb"))
    args = ap.parse_args()
    motor = crear_motor(args)
    intento = "REPRO-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = RAIZ / SALIDA_REL / motor.nombre

    fa, oka, na, extra, job_a = anexoe(motor, intento)
    fp, okp, np_, corte_p, job_p, pb0, job_pb0 = propio(motor, intento)
    cab = ["espacio", "corte", "periodo", "medida", "python_independiente", "motor_sql", "tolerancia", "coincide", "job_id"]
    escribir(base / "comparacion_python_vs_sql.csv", cab, fa + fp)
    resumen = [
        ["intento", intento, "", ""],
        ["motor", motor.nombre, "", ""],
        ["anexoe · bi.v_k_historial (todos los cortes)", f"{oka} de {na} coinciden",
         "filas SQL sin par en Python: " + (str(extra) if extra else "ninguna"), job_a],
        [f"propio · bi.v_kpi_mensual (corte {corte_p})", f"{okp} de {np_} coinciden", "", job_p],
        ["propio · OI con PB ene–may = 0 y ejecución real", f"{len(pb0)} OI",
         "; ".join(f"{r['oi']} {r['moneda']} real {r['real_ene_may']}" for r in pb0), job_pb0],
    ]
    escribir(base / "resumen_reproduccion.csv", ["comprobacion", "resultado", "detalle", "job_id"], resumen)
    for fila in resumen:
        print(" | ".join(str(x) for x in fila))
    print(f"Archivos en {base}")


if __name__ == "__main__":
    main()
