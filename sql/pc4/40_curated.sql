-- PC3 G2 · Caso propio · Objetos candidatos del corte {corte}.

-- @paso curated_dims
CREATE OR REPLACE TABLE {curated}.dim_oi AS
SELECT * FROM {curated}.dim_oi WHERE corte_id <> '{corte}'
UNION ALL
SELECT '{corte}' AS corte_id,
  FARM_FINGERPRINT(CONCAT(oi, '|', CAST(vigente_desde AS STRING))) AS sk_oi,
  oi, nombre_proyecto, frente, clasificacion,
  IF(clasificacion = 'Discrecional', 'Discrecional', 'No discrecional') AS grupo_clasificacion,
  tipo_objetivo, sociedad, pais, tipo_inversion, estado, prioridad, area_solicitante, moneda,
  vigente_desde, vigente_hasta, vigente_hasta IS NULL AS es_actual
FROM {trusted}.oi_scd;

CREATE OR REPLACE TABLE {curated}.fact_pb AS
SELECT * FROM {curated}.fact_pb WHERE corte_id <> '{corte}'
UNION ALL
SELECT '{corte}' AS corte_id, b.oi,
  FARM_FINGERPRINT(CONCAT(s.oi, '|', CAST(s.vigente_desde AS STRING))) AS sk_oi,
  CASE WHEN b.nro_mes BETWEEN 1 AND 12 THEN DATE(b.anio, b.nro_mes, 1) END AS mes,
  b.nro_mes, b.nro_mes = 13 AS es_carry, s.moneda, s.clasificacion AS clasificacion_historica,
  s.frente, s.sociedad, b.monto_pb
FROM {trusted}.f4_pb b
LEFT JOIN {trusted}.oi_scd s
  ON s.oi = b.oi
 AND DATE(b.anio, LEAST(b.nro_mes, 12), 1) >= s.vigente_desde
 AND (s.vigente_hasta IS NULL OR DATE(b.anio, LEAST(b.nro_mes, 12), 1) < s.vigente_hasta);

-- @paso curated_h1
CREATE OR REPLACE TABLE {curated}.fact_ejecucion AS
SELECT * FROM {curated}.fact_ejecucion WHERE corte_id <> '{corte}'
UNION ALL
SELECT '{corte}' AS corte_id, r.oi,
  FARM_FINGERPRINT(CONCAT(s.oi, '|', CAST(s.vigente_desde AS STRING))) AS sk_oi,
  r.fecha_mes AS mes, r.anio, r.nro_mes, s.moneda, s.clasificacion AS clasificacion_historica,
  s.frente, s.sociedad, r.monto AS monto_real, r.version AS version_registro,
  r.lote_id AS lote_origen, r.seq AS seq_origen, r.fecha_mes < m.periodo_abierto AS es_tardio
FROM {trusted}.f1_real r
LEFT JOIN {trusted}.oi_scd s
  ON s.oi = r.oi AND r.fecha_mes >= s.vigente_desde
 AND (s.vigente_hasta IS NULL OR r.fecha_mes < s.vigente_hasta)
LEFT JOIN {control}.lote_meta m ON m.lote_id = r.lote_id;

-- @paso curated_h2
CREATE OR REPLACE TABLE {curated}.fact_ajuste AS
SELECT * FROM {curated}.fact_ajuste WHERE corte_id <> '{corte}'
UNION ALL
SELECT '{corte}' AS corte_id, a.evento_id, a.oi,
  FARM_FINGERPRINT(CONCAT(s.oi, '|', CAST(s.vigente_desde AS STRING))) AS sk_oi,
  a.fecha_evento, DATE_TRUNC(a.fecha_evento, MONTH) AS mes, a.tipo_ajuste, a.moneda,
  s.clasificacion AS clasificacion_historica, s.frente, s.sociedad, a.importe,
  a.lote_id AS lote_origen, a.seq AS seq_origen,
  DATE_TRUNC(a.fecha_evento, MONTH) < m.periodo_abierto AS es_tardio
FROM {trusted}.f2_ajustes a
LEFT JOIN {trusted}.oi_scd s
  ON s.oi = a.oi AND a.fecha_evento >= s.vigente_desde
 AND (s.vigente_hasta IS NULL OR a.fecha_evento < s.vigente_hasta)
LEFT JOIN {control}.lote_meta m ON m.lote_id = a.lote_id;
