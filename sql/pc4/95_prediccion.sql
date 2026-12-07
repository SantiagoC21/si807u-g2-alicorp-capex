-- PC4 G2 · T8 · Conjunto histórico para el examen: lo que se conocía en p_instante y el resultado observado en p_horizonte.
-- Corte conocido en una fecha = último corte publicado cuyos lotes llegaron (fecha_llegada) hasta esa fecha.
CREATE OR REPLACE TABLE FUNCTION {curated}.tf_dataset_prediccion(p_instante DATE, p_horizonte DATE) AS
WITH cortes AS (
  SELECT cp.corte_id, cp.seq, MAX(m.fecha_llegada) AS disponible
  FROM {curated}.cortes_publicados cp, UNNEST(SPLIT(cp.lotes)) AS lote
  JOIN {control}.lote_meta m ON m.lote_id = lote
  GROUP BY cp.corte_id, cp.seq),
cp AS (SELECT corte_id, disponible FROM cortes WHERE disponible <= p_instante ORDER BY seq DESC LIMIT 1),
co AS (SELECT corte_id, disponible FROM cortes WHERE disponible <= p_horizonte ORDER BY seq DESC LIMIT 1),
x AS (
  SELECT f.oi,
    SUM(IF(f.nro_mes = 1, f.monto_real, 0)) AS real_ene, SUM(IF(f.nro_mes = 2, f.monto_real, 0)) AS real_feb,
    SUM(IF(f.nro_mes = 3, f.monto_real, 0)) AS real_mar,
    ANY_VALUE(IF(f.nro_mes = 3, f.lote_origen, NULL)) AS lote_origen_mar, ANY_VALUE(IF(f.nro_mes = 3, f.seq_origen, NULL)) AS seq_origen_mar
  FROM {curated}.fact_ejecucion f JOIN cp ON f.corte_id = cp.corte_id GROUP BY f.oi),
xa AS (
  SELECT a.oi, SUM(a.importe) AS ajustes_ene_mar, SUM(IF(EXTRACT(MONTH FROM a.mes) = 3, a.importe, 0)) AS ajustes_mar, COUNT(*) AS n_ajustes
  FROM {curated}.fact_ajuste a JOIN cp ON a.corte_id = cp.corte_id GROUP BY a.oi),
xp AS (
  SELECT b.oi, SUM(b.monto_pb) AS pb_ene_mar FROM {curated}.fact_pb b JOIN cp ON b.corte_id = cp.corte_id
  WHERE NOT b.es_carry AND b.nro_mes BETWEEN 1 AND 3 GROUP BY b.oi),
xc AS (
  SELECT c.oi, c.clasificacion, c.sociedad, c.frente, c.conocido_desde_corte
  FROM {curated}.tf_catalogo_conocido((SELECT corte_id FROM cp)) c
  WHERE DATE '2026-03-01' >= c.vigente_desde AND (c.vigente_hasta IS NULL OR DATE '2026-03-01' < c.vigente_hasta)),
y AS (
  SELECT f.oi, SUM(f.monto_real) AS real_mar_obs FROM {curated}.fact_ejecucion f JOIN co ON f.corte_id = co.corte_id
  WHERE f.nro_mes = 3 GROUP BY f.oi),
ya AS (
  SELECT a.oi, SUM(a.importe) AS ajustes_mar_obs FROM {curated}.fact_ajuste a JOIN co ON a.corte_id = co.corte_id
  WHERE EXTRACT(MONTH FROM a.mes) = 3 GROUP BY a.oi),
m AS (SELECT lote_id, fecha_llegada FROM {control}.lote_meta)
SELECT x.oi, p_instante AS instante_prediccion, (SELECT corte_id FROM cp) AS corte_prediccion,
  (SELECT disponible FROM cp) AS corte_prediccion_disponible,
  xc.clasificacion AS clasificacion_conocida, xc.sociedad, xc.frente,
  x.real_ene, x.real_feb, x.real_mar, IFNULL(xa.ajustes_ene_mar, 0) AS ajustes_ene_mar, IFNULL(xa.n_ajustes, 0) AS n_ajustes,
  x.real_mar - IFNULL(xa.ajustes_mar, 0) AS neto_mar_conocido, IFNULL(xp.pb_ene_mar, 0) AS pb_ene_mar,
  SAFE_DIVIDE(x.real_ene + x.real_feb + x.real_mar - IFNULL(xa.ajustes_ene_mar, 0), xp.pb_ene_mar) AS avance_ene_mar_conocido,
  DATE '2026-03-01' AS fecha_negocio_mar, mm.fecha_llegada AS mar_disponible_desde, x.lote_origen_mar, x.seq_origen_mar,
  (SELECT corte_id FROM co) AS corte_observacion, (SELECT disponible FROM co) AS fecha_observacion,
  y.real_mar_obs - IFNULL(ya.ajustes_mar_obs, 0) AS y_neto_marzo_revisado,
  (y.real_mar_obs - IFNULL(ya.ajustes_mar_obs, 0)) <> (x.real_mar - IFNULL(xa.ajustes_mar, 0)) AS y_tuvo_revision
FROM x
LEFT JOIN xa USING (oi) LEFT JOIN xp USING (oi) LEFT JOIN xc USING (oi) LEFT JOIN y USING (oi) LEFT JOIN ya USING (oi)
LEFT JOIN m mm ON mm.lote_id = x.lote_origen_mar;
