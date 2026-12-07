"""Operación: permisos del rol BI, prueba de acceso permitido/denegado y comparación de consultas (P7).

Solo funcionan con el motor BigQuery.
"""
import csv
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def _enmascarar(texto):
    texto = re.sub(r"([A-Za-z0-9._%+-]{2})[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+)", r"\1***@\2", str(texto))
    return texto


def _exigir_bigquery(esp):
    if esp.motor.nombre != "bigquery":
        raise SystemExit("Este comando solo aplica al motor BigQuery (nube).")


def permisos(esp, email):
    """Rol BI = lectura del dataset <prefijo>_bi y ejecución de consultas. Sin acceso a raw, trusted, control ni curated."""
    _exigir_bigquery(esp)
    bq, cli, proy = esp.motor.bq, esp.motor.cli, esp.motor.proyecto
    ds_bi = cli.get_dataset(f"{proy}.{esp.ds['bi']}")
    entradas = list(ds_bi.access_entries)
    if not any(e.entity_id == email for e in entradas):
        entradas.append(bq.AccessEntry(role="READER", entity_type="userByEmail", entity_id=email))
        ds_bi.access_entries = entradas
        cli.update_dataset(ds_bi, ["access_entries"])
    # Las vistas de <prefijo>_bi leen curated: se autoriza el dataset bi (solo sus vistas) sobre curated.
    ds_cur = cli.get_dataset(f"{proy}.{esp.ds['curated']}")
    entradas = list(ds_cur.access_entries)
    autorizado = {"dataset": {"projectId": proy, "datasetId": esp.ds["bi"]}, "targetTypes": ["VIEWS"]}
    if not any(e.entity_type == "dataset" and e.entity_id == autorizado for e in entradas):
        entradas.append(bq.AccessEntry(None, "dataset", autorizado))
        ds_cur.access_entries = entradas
        cli.update_dataset(ds_cur, ["access_entries"])
    esp.evento("PERMISOS", f"READER en {esp.ds['bi']} para {_enmascarar(email)}; {esp.ds['bi']} autorizado sobre {esp.ds['curated']}")
    # bigquery.jobUser permite crear consultas; serviceusage.serviceUsageConsumer permite usar la API del proyecto.
    for rol in ("roles/bigquery.jobUser", "roles/serviceusage.serviceUsageConsumer"):
        cmd = ["gcloud", "projects", "add-iam-policy-binding", proy, f"--member=user:{email}",
               f"--role={rol}", "--condition=None"]
        if shutil.which("gcloud"):
            r = subprocess.run(cmd, capture_output=True, text=True)
            esp.evento("PERMISOS", f"{rol} para {_enmascarar(email)}: "
                                   f"{'OK' if r.returncode == 0 else 'ERROR ' + _enmascarar(r.stderr.strip()[-300:])}")
        else:
            print("Ejecuta en Cloud Shell:\n  " + " ".join(cmd))


def probar_acceso(esp, proyecto_datos=None):
    """Ejecutar con la cuenta BI (en su propia sesión de Cloud Shell). Registra un permitido y dos denegados."""
    _exigir_bigquery(esp)
    proy = proyecto_datos or esp.motor.proyecto
    casos = [("PERMITIDO esperado", f"SELECT corte_id, COUNT(*) AS filas FROM `{proy}.{esp.ds['bi']}.v_kpi_mensual` GROUP BY corte_id"),
             ("DENEGADO esperado", f"SELECT COUNT(*) AS filas FROM `{proy}.{esp.ds['raw']}.f1_real_lineas`"),
             ("DENEGADO esperado", f"SELECT COUNT(*) AS filas FROM `{proy}.{esp.ds['curated']}.fact_ejecucion`")]
    ruta = esp.dir_ev / "P7_acceso_rol_bi.csv"
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["caso", "consulta", "resultado", "job_id", "detalle"])
        for caso, sql in casos:
            try:
                job = esp.motor.cli.query(sql, job_id_prefix="pc3_p7_acceso_")
                filas = [dict(r.items()) for r in job.result()]
                w.writerow([caso, sql, "PERMITIDO", job.job_id, json.dumps(filas, default=str)])
                print(f"{caso}: PERMITIDO -> {filas}")
            except Exception as e:  # el 403 es el resultado esperado en los casos denegados
                msg = _enmascarar(str(e).splitlines()[0])[:300]
                w.writerow([caso, sql, "DENEGADO", "", msg])
                print(f"{caso}: DENEGADO -> {msg}")
    print(f"Resultado guardado en {ruta}")


def finops(esp):
    """Compara dos consultas equivalentes (vista sobre hechos vs tabla agregada) con caché desactivada."""
    _exigir_bigquery(esp)
    esp.q("CREATE OR REPLACE TABLE {curated}.agg_kpi_mensual AS SELECT * FROM {bi}.v_kpi_mensual", "finops_materializar")
    consultas = {
        "Q1_vista_sobre_hechos": "SELECT periodo, moneda, k2_ejecucion_neta, k3_avance_acum FROM {bi}.v_kpi_mensual ORDER BY periodo, moneda",
        "Q2_tabla_agregada": "SELECT periodo, moneda, k2_ejecucion_neta, k3_avance_acum FROM {curated}.agg_kpi_mensual ORDER BY periodo, moneda"}
    filas_csv, firmas = [], {}
    for nombre, sql in consultas.items():
        texto = esp.render(sql)
        _, seco = esp.motor.ejecutar(texto, f"finops_{nombre}_dry", dry_run=True)
        res, info = esp.motor.ejecutar(texto, f"finops_{nombre}", cache=False, etiquetas=esp.etiquetas())
        esp._registrar_job(f"finops_{nombre}", info)
        firmas[nombre] = hashlib.md5(json.dumps(res, default=str, sort_keys=True).encode()).hexdigest()
        filas_csv.append([nombre, texto, seco["bytes_procesados"], info["bytes_procesados"], info["bytes_facturados"],
                          info["duracion_ms"], info["cache"], info["job_id"], firmas[nombre]])
    iguales = len(set(firmas.values())) == 1
    almacen = []
    for capa, ds in esp.ds.items():
        try:
            r, _ = esp.motor.ejecutar(f"SELECT SUM(size_bytes) AS bytes_total, SUM(row_count) AS filas_total FROM `{esp.motor.proyecto}.{ds}.__TABLES__`",
                                      f"finops_almacen_{capa}")
            almacen.append([capa, ds, r[0]["bytes_total"] or 0, r[0]["filas_total"] or 0])
        except Exception as e:
            almacen.append([capa, ds, "no disponible", str(e)[:120]])
    jobs, _ = esp.motor.ejecutar(f"SELECT COUNT(*) AS jobs, SUM(bytes_procesados) AS procesados, SUM(bytes_facturados) AS facturados "
                                 f"FROM `{esp.motor.proyecto}.{esp.ds['control']}.jobs`", "finops_jobs")
    ruta = esp.dir_ev / "P7_finops.csv"
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["consulta", "sql", "bytes_estimados_dry_run", "bytes_procesados", "bytes_facturados", "duracion_ms",
                    "cache", "job_id", "firma_resultado"])
        w.writerows(filas_csv)
        w.writerow([])
        w.writerow(["resultados_iguales", iguales])
        w.writerow([])
        w.writerow(["capa", "dataset", "bytes_almacenados", "filas"])
        w.writerows(almacen)
        w.writerow([])
        w.writerow(["jobs_registrados", "bytes_procesados_total", "bytes_facturados_total"])
        w.writerow([jobs[0]["jobs"], jobs[0]["procesados"], jobs[0]["facturados"]])
    esp.evento("FINOPS", f"Q1 vs Q2 resultados iguales={iguales}; detalle en {ruta.name}")
    print(f"Comparación guardada en {ruta}")
    for fila in filas_csv:
        print(f"  {fila[0]}: dry-run {fila[2]} B | procesados {fila[3]} B | facturados {fila[4]} B | {fila[5]} ms | cache {fila[6]}")
    print(f"  Resultados iguales: {iguales}")
