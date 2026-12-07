"""PC4 · T7 · Comparación de estrategias de consulta (directa vs agregación materializada) en BigQuery.
5 repeticiones por combinación, orden alternado, caché desactivada. Escribe evidencias/pc4/t7_*.csv."""
import csv, hashlib, statistics, sys
from google.cloud import bigquery
P = sys.argv[1] if len(sys.argv) > 1 else "ine-alicorp"
D = "g2_pc4perf"
def q1_dir(c): return f"""SELECT mes, SUM(bruto) AS bruto, SUM(ajustes) AS ajustes, SUM(bruto) - SUM(ajustes) AS neto FROM (
  SELECT mes, monto_real AS bruto, CAST(0 AS NUMERIC) AS ajustes FROM {D}.fact_ejecucion WHERE corte_id = '{c}'
  UNION ALL SELECT mes, CAST(0 AS NUMERIC), importe FROM {D}.fact_ajuste WHERE corte_id = '{c}') GROUP BY mes ORDER BY mes"""
def q1_opt(c): return f"""SELECT mes, SUM(bruto) AS bruto, SUM(ajustes) AS ajustes, SUM(neto) AS neto FROM {D}.agg_kpi
  WHERE corte_hechos = '{c}' AND corte_catalogo = '{c}' GROUP BY mes ORDER BY mes"""
PIVOT = """SELECT mes, clasificacion, SUM(IF(esc = 'A', v, 0)) AS A, SUM(IF(esc = 'B', v, 0)) AS B, SUM(IF(esc = 'C', v, 0)) AS C,
  SUM(IF(esc = 'B', v, 0)) - SUM(IF(esc = 'A', v, 0)) AS efecto_hechos, SUM(IF(esc = 'C', v, 0)) - SUM(IF(esc = 'B', v, 0)) AS efecto_reclasif
  FROM u GROUP BY mes, clasificacion ORDER BY mes, clasificacion"""
Q2_DIR = f"""WITH pares AS (SELECT 'A' AS esc, 'C1_L1' AS ch, 'C1_L1' AS cc UNION ALL SELECT 'B', 'C2_L2', 'C1_L1' UNION ALL SELECT 'C', 'C2_L2', 'C2_L2'),
u AS (
  SELECT p.esc, f.mes, c.clasificacion, f.monto_real AS v FROM pares p JOIN {D}.fact_ejecucion f ON f.corte_id = p.ch
  JOIN {D}.dim_oi c ON c.corte_id = p.cc AND c.oi = f.oi AND f.mes >= c.vigente_desde AND (c.vigente_hasta IS NULL OR f.mes < c.vigente_hasta)
  UNION ALL
  SELECT p.esc, j.mes, c.clasificacion, -j.importe FROM pares p JOIN {D}.fact_ajuste j ON j.corte_id = p.ch
  JOIN {D}.dim_oi c ON c.corte_id = p.cc AND c.oi = j.oi AND j.fecha_evento >= c.vigente_desde AND (c.vigente_hasta IS NULL OR j.fecha_evento < c.vigente_hasta))
{PIVOT}"""
Q2_OPT = f"WITH u AS (SELECT esc, mes, clasificacion, neto AS v FROM {D}.agg_kpi)\n{PIVOT}"
Q3 = f"""SELECT f.oi, f.mes, f.monto_real, c.clasificacion, c.sociedad FROM {D}.fact_ejecucion f
  JOIN {D}.dim_oi c ON c.corte_id = 'C2_L2' AND c.oi = f.oi AND f.mes >= c.vigente_desde AND (c.vigente_hasta IS NULL OR f.mes < c.vigente_hasta)
  WHERE f.corte_id = 'C2_L2' AND f.nro_mes = 3 AND c.clasificacion = 'Mitigación de riesgo' ORDER BY f.oi"""
COMBOS = [("Q1 total por período · C1", q1_dir("C1_L1"), q1_opt("C1_L1")),
          ("Q1 total por período · C2", q1_dir("C2_L2"), q1_opt("C2_L2")),
          ("Q2 puente por segmento C1→C2", Q2_DIR, Q2_OPT),
          ("Q3 detalle de registros · C2 Mitigación marzo", Q3, Q3)]
cli = bigquery.Client(project=P)
def correr(sql, etiqueta):
    job = cli.query(sql, job_config=bigquery.QueryJobConfig(use_query_cache=False, labels={"espacio": "pc4perf", "paso": "t7"}))
    filas = [tuple(r.values()) for r in job.result()]
    firma = hashlib.md5("\n".join("|".join(str(x) for x in f) for f in filas).encode()).hexdigest()
    ms = (job.ended - job.started).total_seconds() * 1000
    return {"consulta": etiqueta[0], "estrategia": etiqueta[1], "rep": etiqueta[2], "job_id": job.job_id, "latencia_ms": round(ms),
            "bytes_procesados": job.total_bytes_processed, "bytes_facturados": job.total_bytes_billed, "cache": job.cache_hit,
            "filas": len(filas), "firma": firma}, filas
med, res = [], {}
for rep in range(1, 6):
    for nombre, sdir, sopt in COMBOS:
        orden = [("directa", sdir), ("optimizada", sopt)] if rep % 2 else [("optimizada", sopt), ("directa", sdir)]
        for est, sql in orden:
            m, filas = correr(sql, (nombre, est, rep)); med.append(m); res[(nombre, est)] = filas
            print(f"rep {rep} · {nombre} · {est}: {m['latencia_ms']} ms · {m['bytes_facturados']} B facturados · {m['filas']} filas")
with open("evidencias/pc4/t7_mediciones.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(med[0].keys())); w.writeheader(); w.writerows(med)
resumen = []
for nombre, _, _ in COMBOS:
    for est in ("directa", "optimizada"):
        xs = [m for m in med if m["consulta"] == nombre and m["estrategia"] == est]
        lat = [m["latencia_ms"] for m in xs]
        resumen.append({"consulta": nombre, "estrategia": est, "mediana_ms": statistics.median(lat), "max_ms": max(lat),
                        "bytes_procesados": xs[0]["bytes_procesados"], "bytes_facturados": xs[0]["bytes_facturados"],
                        "firmas_distintas": len({m["firma"] for m in xs}), "cache_alguna": any(m["cache"] for m in xs)})
    eq = res[(nombre, "directa")] == res[(nombre, "optimizada")]
    print(f"EQUIVALENCIA {nombre}: {'IGUAL' if eq else 'DISTINTA'}")
with open("evidencias/pc4/t7_resumen.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(resumen[0].keys())); w.writeheader(); w.writerows(resumen)
for r in resumen: print(r)
print("Q1 C2 (directa):", res[("Q1 total por período · C2", "directa")])
print("Q2 (directa):", res[("Q2 puente por segmento C1→C2", "directa")])
