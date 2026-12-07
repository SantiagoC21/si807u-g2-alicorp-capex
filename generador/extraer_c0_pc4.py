
"""PC4 · SI807U · Grupo 2 · Extracción del lote L0 del espacio pc4val desde el corte C3 de la PC3.

Qué hace (solo LEE de BigQuery; escribe archivos en Cloud Shell):
  1. Toma de g2_propio_curated el estado publicado en C3 (PEN, enero-marzo 2026) y completa los
     campos de contrato que curated no guarda (versión, fecha de actualización, etc.) desde g2_propio_trusted.
  2. Verifica que trusted coincida con C3 clave por clave y que los totales cuadren con los valores
     esperados del diseño de escenarios (paso 2). Si algo no cuadra, se detiene sin escribir.
  3. Escribe datos/pc4val/L0/{f1_real.csv, f2_ajustes.jsonl, f3_catalogo.csv, f4_pb.csv} con el formato
     de los contratos v1.0 y un manifiesto con job_id, filas y MD5 por archivo (trazabilidad C3 -> C0).

Uso: python3 generador/extraer_c0_pc4.py --proyecto ine-alicorp
"""
import argparse
import csv
import hashlib
import json
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from google.cloud import bigquery

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "datos" / "pc4val" / "L0"
MANIFIESTO = RAIZ / "datos" / "pc4val" / "MANIFIESTO_C0.csv"
ETIQUETAS = {"espacio": "pc4val", "paso": "extraccion_c0", "corte_origen": "c3"}

CAB_F1 = ["oi", "anio", "nro_mes", "monto", "version", "fecha_actualizacion_origen"]
CAB_F2 = ["evento_id", "oi", "fecha_evento", "tipo_ajuste", "importe", "moneda", "version",
          "fecha_actualizacion_origen", "usuario_registro"]
CAB_F3 = ["oi", "nombre_proyecto", "frente", "clasificacion", "tipo_objetivo", "sociedad", "pais",
          "tipo_inversion", "estado", "anio_inicio", "prioridad", "area_solicitante", "moneda",
          "vigente_desde", "fecha_actualizacion_origen"]
CAB_PB = ["oi", "anio", "nro_mes", "monto_pb", "version", "fecha_actualizacion_origen"]

# Valores esperados fijados en el paso 2 (PEN, corte C3, enero-marzo)
ESPERADO = {
    "f1_filas": 717, "f2_filas": 25, "pb_filas": 717,
    "f1_por_mes": {1: Decimal("9747"), 2: Decimal("9530"), 3: Decimal("10684")},
    "f2_total": Decimal("170.10"),
    "pb_por_mes": {1: Decimal("12922"), 2: Decimal("12662"), 3: Decimal("12249")},
}

SQL = {
    "f1": """
SELECT t.oi, t.anio, t.nro_mes, t.monto, t.version, t.fecha_actualizacion_origen,
       c.oi AS oi_c3, c.monto_real AS monto_c3, c.version_registro AS version_c3
FROM `{p}.g2_propio_curated.fact_ejecucion` c
LEFT JOIN `{p}.g2_propio_trusted.f1_real` t
  ON t.oi = c.oi AND t.anio = c.anio AND t.nro_mes = c.nro_mes
WHERE c.corte_id = 'C3' AND c.moneda = 'PEN' AND c.anio = 2026 AND c.nro_mes BETWEEN 1 AND 3
ORDER BY c.oi, c.nro_mes""",
        "f2": """
SELECT t.evento_id, t.oi, t.fecha_evento, t.tipo_ajuste, t.importe, t.moneda, t.version,
       t.fecha_actualizacion_origen,
       JSON_VALUE(t.linea, '$.usuario_registro') AS usuario_registro,
       c.evento_id AS evento_c3, c.importe AS importe_c3
FROM `{p}.g2_propio_curated.fact_ajuste` c
LEFT JOIN `{p}.g2_propio_trusted.f2_ajustes` t ON t.evento_id = c.evento_id
WHERE c.corte_id = 'C3' AND c.moneda = 'PEN' AND c.mes BETWEEN '2026-01-01' AND '2026-03-01'
ORDER BY c.evento_id""",
    "f3": """
SELECT t.oi, t.nombre_proyecto, t.frente, t.clasificacion, t.tipo_objetivo, t.sociedad, t.pais,
       t.tipo_inversion, t.estado, t.anio_inicio, t.prioridad, t.area_solicitante, t.moneda,
       t.vigente_desde, t.fecha_actualizacion_origen,
       d.oi AS oi_c3, d.clasificacion AS clasificacion_c3
FROM `{p}.g2_propio_curated.dim_oi` d
LEFT JOIN `{p}.g2_propio_trusted.f3_catalogo` t
  ON t.oi = d.oi AND t.vigente_desde = d.vigente_desde
WHERE d.corte_id = 'C3' AND d.moneda = 'PEN'
ORDER BY d.oi, d.vigente_desde""",
        "pb": """
SELECT t.oi, t.anio, t.nro_mes, t.monto_pb, t.version,
       NULLIF(TRIM(SPLIT(t.linea, ',')[SAFE_OFFSET(5)]), '') AS fecha_actualizacion_origen,
       c.oi AS oi_c3, c.monto_pb AS monto_c3
FROM `{p}.g2_propio_curated.fact_pb` c
LEFT JOIN `{p}.g2_propio_trusted.f4_pb` t
  ON t.oi = c.oi AND t.anio = EXTRACT(YEAR FROM c.mes) AND t.nro_mes = c.nro_mes
WHERE c.corte_id = 'C3' AND c.moneda = 'PEN' AND c.nro_mes BETWEEN 1 AND 3
ORDER BY c.oi, c.nro_mes""",
}


def dec(v):
    return Decimal(str(v)) if v is not None else None


def fmt(v):
    """Formato de texto igual al de los lotes de la PC3: fechas AAAA-MM-DD, números sin notación científica."""
    if v is None:
        return ""
    if isinstance(v, Decimal):
        return format(v.normalize(), "f")
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    return str(v)


def consultar(cliente, proyecto, nombre):
    job = cliente.query(SQL[nombre].format(p=proyecto),
                        job_config=bigquery.QueryJobConfig(labels=ETIQUETAS, use_query_cache=False))
    filas = [dict(r.items()) for r in job.result()]
    print(f"  {nombre}: {len(filas)} filas · job_id {job.job_id}")
    return filas, job.job_id


def verificar(errores, condicion, mensaje):
    if not condicion:
        errores.append(mensaje)


def validar(datos):
    """Comprueba que trusted coincide con C3 y que los totales son los del diseño de escenarios."""
    e = []
    f1, f2, f3, pb = datos["f1"], datos["f2"], datos["f3"], datos["pb"]

    verificar(e, len(f1) == ESPERADO["f1_filas"], f"F1: {len(f1)} filas, se esperaban {ESPERADO['f1_filas']}")
    verificar(e, len(f2) == ESPERADO["f2_filas"], f"F2: {len(f2)} filas, se esperaban {ESPERADO['f2_filas']}")
    verificar(e, len(pb) == ESPERADO["pb_filas"], f"PB: {len(pb)} filas, se esperaban {ESPERADO['pb_filas']}")

    for r in f1:
        verificar(e, r["oi"] is not None, f"F1: {r['oi_c3']} sin fila en trusted")
        verificar(e, dec(r["monto"]) == dec(r["monto_c3"]), f"F1: monto distinto en {r['oi_c3']}-{r['nro_mes']}")
        verificar(e, r["version"] == r["version_c3"], f"F1: versión distinta en {r['oi_c3']}-{r['nro_mes']}")
    for r in f2:
        verificar(e, r["evento_id"] is not None, f"F2: {r['evento_c3']} sin fila en trusted")
        verificar(e, dec(r["importe"]) == dec(r["importe_c3"]), f"F2: importe distinto en {r['evento_c3']}")
    for r in f3:
        verificar(e, r["oi"] is not None, f"F3: {r['oi_c3']} sin fila en trusted")
        verificar(e, r["clasificacion"] == r["clasificacion_c3"], f"F3: clasificación distinta en {r['oi_c3']}")
    for r in pb:
        verificar(e, r["oi"] is not None, f"PB: {r['oi_c3']} sin fila en trusted")
        verificar(e, dec(r["monto_pb"]) == dec(r["monto_c3"]), f"PB: monto distinto en {r['oi_c3']}-{r['nro_mes']}")

    for mes, esperado in ESPERADO["f1_por_mes"].items():
        obs = sum(dec(r["monto_c3"]) for r in f1 if r["nro_mes"] == mes)
        verificar(e, obs == esperado, f"F1 mes {mes}: total {obs}, se esperaba {esperado}")
    obs = sum(dec(r["importe_c3"]) for r in f2)
    verificar(e, obs == ESPERADO["f2_total"], f"F2: total {obs}, se esperaba {ESPERADO['f2_total']}")
    for mes, esperado in ESPERADO["pb_por_mes"].items():
        obs = sum(dec(r["monto_c3"]) for r in pb if r["nro_mes"] == mes)
        verificar(e, obs == esperado, f"PB mes {mes}: total {obs}, se esperaba {esperado}")

    # trusted parsea los CSV con SPLIT(linea, ','): ningún valor puede contener comas
    for nombre, cab in (("f1", CAB_F1), ("f3", CAB_F3), ("pb", CAB_PB)):
        for r in datos[nombre]:
            for campo in cab:
                verificar(e, "," not in fmt(r.get(campo)), f"{nombre}: coma dentro de {campo} en {r.get('oi')}")
    return e


def escribir_csv(ruta, cab, filas):
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cab)
        for r in filas:
            w.writerow([fmt(r[c]) for c in cab])


def escribir_jsonl(ruta, filas):
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        for r in filas:
            reg = {}
            for c in CAB_F2:
                v = r[c]
                if c == "importe":
                    v = format(dec(v).quantize(Decimal("0.01")), "f")
                elif c == "version":
                    v = int(v)
                elif isinstance(v, (date, datetime)):
                    v = v.isoformat()
                reg[c] = v
            f.write(json.dumps(reg, ensure_ascii=False) + "\n")


def md5(ruta):
    return hashlib.md5(ruta.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description="Extrae el L0 de pc4val desde el corte C3 de la PC3")
    ap.add_argument("--proyecto", required=True)
    args = ap.parse_args()

    cliente = bigquery.Client(project=args.proyecto)
    print("Consultando el corte C3 (PEN, enero-marzo 2026)...")
    datos, jobs = {}, {}
    for nombre in ("f1", "f2", "f3", "pb"):
        datos[nombre], jobs[nombre] = consultar(cliente, args.proyecto, nombre)

    errores = validar(datos)
    if errores:
        print("\nNO SE ESCRIBIÓ NADA. Diferencias encontradas:")
        for m in errores[:30]:
            print("  -", m)
        sys.exit(1)
    print("Validación conforme: trusted coincide con C3 y los totales son los esperados.")

    DESTINO.mkdir(parents=True, exist_ok=True)
    archivos = [
        ("f1_real.csv", "f1", lambda r: escribir_csv(r, CAB_F1, datos["f1"])),
        ("f2_ajustes.jsonl", "f2", lambda r: escribir_jsonl(r, datos["f2"])),
        ("f3_catalogo.csv", "f3", lambda r: escribir_csv(r, CAB_F3, datos["f3"])),
        ("f4_pb.csv", "pb", lambda r: escribir_csv(r, CAB_PB, datos["pb"])),
    ]
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(MANIFIESTO, "w", newline="", encoding="utf-8") as fm:
        w = csv.writer(fm, lineterminator="\n")
        w.writerow(["archivo", "filas", "md5", "job_id_extraccion", "corte_origen", "moneda", "meses", "ts_utc"])
        for archivo, nombre, escribir in archivos:
            ruta = DESTINO / archivo
            escribir(ruta)
            w.writerow([f"datos/pc4val/L0/{archivo}", len(datos[nombre]), md5(ruta), jobs[nombre],
                        "g2_propio · C3", "PEN", "2026-01..2026-03", ts])
            print(f"  escrito {ruta.relative_to(RAIZ)} ({len(datos[nombre])} filas)")
    print(f"Manifiesto: {MANIFIESTO.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
