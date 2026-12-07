-- PC4 · SI807U · Grupo 2 · Paso 6 · Conciliación por grano (versión 1.0).
-- Cada hecho se AGREGA POR SEPARADO al grano común (mes x moneda x clasificación x sociedad x frente) usando el
-- catálogo conocido en p_corte_catalogo; recién después se combinan los conjuntos agregados (UNION ALL + SUM).
-- Así nunca se cruzan filas de detalle (no hay multiplicación) y se conservan los grupos presentes en un solo hecho.
-- Razones: K3 = SUM(neto acumulado) / SUM(pb acumulado); K5 = SUM(ajustes_tardios) / SUM(bruto);
-- K6 = SUM(neto no discrecional) / SUM(neto). Siempre desde estas sumas, nunca promediando porcentajes.

CREATE OR REPLACE TABLE FUNCTION {curated}.tf_kpi_grano(p_corte_hechos STRING, p_corte_catalogo STRING) AS
WITH e AS (
  SELECT mes, moneda, clasificacion_atribuida AS clasificacion, sociedad, frente,
    COUNT(*) AS filas_ejecucion, SUM(monto_real) AS bruto
  FROM {curated}.tf_ejecucion_atribuida(p_corte_hechos, p_corte_catalogo)
  GROUP BY mes, moneda, clasificacion, sociedad, frente),
a AS (
  SELECT mes, moneda, clasificacion_atribuida AS clasificacion, sociedad, frente,
    COUNT(*) AS filas_ajuste, SUM(importe) AS ajustes,
    SUM(IF(IFNULL(es_tardio, FALSE), importe, 0)) AS ajustes_tardios
  FROM {curated}.tf_ajuste_atribuido(p_corte_hechos, p_corte_catalogo)
  GROUP BY mes, moneda, clasificacion, sociedad, frente),
p AS (
  SELECT b.mes, b.moneda, c.clasificacion, c.sociedad, c.frente,
    COUNT(*) AS filas_pb, SUM(b.monto_pb) AS pb
  FROM {curated}.fact_pb b
  LEFT JOIN {curated}.tf_catalogo_conocido(p_corte_catalogo) c
    ON c.oi = b.oi AND b.mes >= c.vigente_desde AND (c.vigente_hasta IS NULL OR b.mes < c.vigente_hasta)
  WHERE b.corte_id = p_corte_hechos AND NOT b.es_carry
  GROUP BY b.mes, b.moneda, c.clasificacion, c.sociedad, c.frente),
u AS (
  SELECT mes, moneda, clasificacion, sociedad, frente, filas_ejecucion, 0 AS filas_ajuste, 0 AS filas_pb,
    bruto, CAST(0 AS NUMERIC) AS ajustes, CAST(0 AS NUMERIC) AS ajustes_tardios, CAST(0 AS NUMERIC) AS pb FROM e
  UNION ALL
  SELECT mes, moneda, clasificacion, sociedad, frente, 0, filas_ajuste, 0,
    CAST(0 AS NUMERIC), ajustes, ajustes_tardios, CAST(0 AS NUMERIC) FROM a
  UNION ALL
  SELECT mes, moneda, clasificacion, sociedad, frente, 0, 0, filas_pb,
    CAST(0 AS NUMERIC), CAST(0 AS NUMERIC), CAST(0 AS NUMERIC), pb FROM p)
SELECT p_corte_hechos AS corte_hechos, p_corte_catalogo AS corte_catalogo,
  mes, FORMAT_DATE('%Y-%m', mes) AS periodo, moneda, clasificacion,
  IF(clasificacion = 'Discrecional', 'Discrecional', 'No discrecional') AS grupo_clasificacion,
  sociedad, frente,
  SUM(filas_ejecucion) AS filas_ejecucion, SUM(filas_ajuste) AS filas_ajuste, SUM(filas_pb) AS filas_pb,
  SUM(bruto) AS bruto, SUM(ajustes) AS ajustes, SUM(ajustes_tardios) AS ajustes_tardios,
  SUM(bruto) - SUM(ajustes) AS neto, SUM(pb) AS pb,
  CASE WHEN SUM(filas_ejecucion) > 0 AND SUM(filas_ajuste) > 0 THEN 'ejecucion+ajuste'
       WHEN SUM(filas_ejecucion) > 0 THEN 'solo_ejecucion'
       WHEN SUM(filas_ajuste) > 0 THEN 'solo_ajuste'
       ELSE 'solo_pb' END AS presencia
FROM u
GROUP BY mes, moneda, clasificacion, sociedad, frente;
