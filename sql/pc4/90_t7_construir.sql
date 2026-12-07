CREATE OR REPLACE TABLE g2_pc4perf.dim_oi AS
SELECT d.corte_id, CONCAT(d.oi, '-', FORMAT('%03d', r)) AS oi, d.clasificacion, d.sociedad, d.frente, d.moneda,
  d.vigente_desde, d.vigente_hasta
FROM g2_pc4val_curated.dim_oi d, UNNEST(GENERATE_ARRAY(1, 200)) AS r
WHERE d.corte_id IN ('C1_L1', 'C2_L2');
CREATE OR REPLACE TABLE g2_pc4perf.fact_ejecucion AS
SELECT f.corte_id, CONCAT(f.oi, '-', FORMAT('%03d', r)) AS oi, f.mes, f.nro_mes, f.moneda, f.monto_real
FROM g2_pc4val_curated.fact_ejecucion f, UNNEST(GENERATE_ARRAY(1, 200)) AS r
WHERE f.corte_id IN ('C1_L1', 'C2_L2');
CREATE OR REPLACE TABLE g2_pc4perf.fact_ajuste AS
SELECT a.corte_id, CONCAT(a.evento_id, '-', FORMAT('%03d', r)) AS evento_id, CONCAT(a.oi, '-', FORMAT('%03d', r)) AS oi,
  a.fecha_evento, a.mes, a.moneda, a.importe
FROM g2_pc4val_curated.fact_ajuste a, UNNEST(GENERATE_ARRAY(1, 200)) AS r
WHERE a.corte_id IN ('C1_L1', 'C2_L2');
CREATE OR REPLACE TABLE g2_pc4perf.agg_kpi AS
WITH pares AS (
  SELECT 'A' AS esc, 'C1_L1' AS ch, 'C1_L1' AS cc UNION ALL SELECT 'B', 'C2_L2', 'C1_L1' UNION ALL SELECT 'C', 'C2_L2', 'C2_L2'),
e AS (
  SELECT p.esc, p.ch, p.cc, f.mes, f.moneda, c.clasificacion, c.sociedad, c.frente,
    COUNT(*) AS filas_e, 0 AS filas_a, SUM(f.monto_real) AS bruto, CAST(0 AS NUMERIC) AS ajustes
  FROM pares p JOIN g2_pc4perf.fact_ejecucion f ON f.corte_id = p.ch
  JOIN g2_pc4perf.dim_oi c ON c.corte_id = p.cc AND c.oi = f.oi AND f.mes >= c.vigente_desde
   AND (c.vigente_hasta IS NULL OR f.mes < c.vigente_hasta)
  GROUP BY 1, 2, 3, 4, 5, 6, 7, 8),
a AS (
  SELECT p.esc, p.ch, p.cc, j.mes, j.moneda, c.clasificacion, c.sociedad, c.frente,
    0, COUNT(*), CAST(0 AS NUMERIC), SUM(j.importe)
  FROM pares p JOIN g2_pc4perf.fact_ajuste j ON j.corte_id = p.ch
  JOIN g2_pc4perf.dim_oi c ON c.corte_id = p.cc AND c.oi = j.oi AND j.fecha_evento >= c.vigente_desde
   AND (c.vigente_hasta IS NULL OR j.fecha_evento < c.vigente_hasta)
  GROUP BY 1, 2, 3, 4, 5, 6, 7, 8)
SELECT esc, ch AS corte_hechos, cc AS corte_catalogo, mes, moneda, clasificacion, sociedad, frente,
  SUM(filas_e) AS filas_ejecucion, SUM(filas_a) AS filas_ajuste, SUM(bruto) AS bruto, SUM(ajustes) AS ajustes,
  SUM(bruto) - SUM(ajustes) AS neto
FROM (SELECT * FROM e UNION ALL SELECT * FROM a)
GROUP BY 1, 2, 3, 4, 5, 6, 7, 8;
