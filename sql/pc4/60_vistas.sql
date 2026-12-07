-- PC3 G2 · Caso propio · Vistas de consumo (dataset bi), versión 1.0.
-- Todas leen el corte apuntado por {curated}.corte_publicado. Montos en moneda original: nunca se suman PEN y USD.

CREATE OR REPLACE VIEW {bi}.v_corte_publicado AS
SELECT corte_id, ts_publicacion, TIMESTAMP_SUB(ts_publicacion, INTERVAL 5 HOUR) AS publicacion_hora_lima, lotes
FROM {curated}.corte_publicado;

-- Base común de KPIs. Cada hecho se agrega por separado al grano mes x moneda x frente x sociedad x
-- clasificación histórica y luego se combinan con UNION ALL + GROUP BY (sin unir filas de detalle).
CREATE OR REPLACE VIEW {bi}.v_kpi_base AS
WITH p AS (SELECT corte_id FROM {curated}.corte_publicado),
ult AS (SELECT MAX(f.mes) AS mes_max FROM {curated}.fact_ejecucion f JOIN p ON f.corte_id = p.corte_id),
u AS (
  SELECT f.mes, f.moneda, f.frente, f.sociedad, f.clasificacion_historica,
    f.monto_real AS real_bruto, CAST(0 AS NUMERIC) AS ajustes, CAST(0 AS NUMERIC) AS ajustes_tardios,
    CAST(0 AS NUMERIC) AS pb
  FROM {curated}.fact_ejecucion f JOIN p ON f.corte_id = p.corte_id
  UNION ALL
  SELECT a.mes, a.moneda, a.frente, a.sociedad, a.clasificacion_historica,
    CAST(0 AS NUMERIC), a.importe, IF(a.es_tardio, a.importe, CAST(0 AS NUMERIC)), CAST(0 AS NUMERIC)
  FROM {curated}.fact_ajuste a JOIN p ON a.corte_id = p.corte_id
  UNION ALL
  SELECT b.mes, b.moneda, b.frente, b.sociedad, b.clasificacion_historica,
    CAST(0 AS NUMERIC), CAST(0 AS NUMERIC), CAST(0 AS NUMERIC), b.monto_pb
  FROM {curated}.fact_pb b JOIN p ON b.corte_id = p.corte_id
  WHERE NOT b.es_carry)
SELECT p.corte_id, u.mes, FORMAT_DATE('%Y-%m', u.mes) AS periodo, u.moneda, u.frente, u.sociedad,
  u.clasificacion_historica,
  IF(u.clasificacion_historica = 'Discrecional', 'Discrecional', 'No discrecional') AS grupo_clasificacion,
  SUM(u.real_bruto) AS real_bruto, SUM(u.ajustes) AS ajustes, SUM(u.real_bruto) - SUM(u.ajustes) AS real_neto,
  SUM(u.ajustes_tardios) AS ajustes_tardios, SUM(u.pb) AS pb
FROM u CROSS JOIN p CROSS JOIN ult
WHERE u.mes <= ult.mes_max
GROUP BY p.corte_id, u.mes, u.moneda, u.frente, u.sociedad, u.clasificacion_historica;

-- Los seis KPIs por mes y moneda (las razones se calculan desde numerador y denominador).
CREATE OR REPLACE VIEW {bi}.v_kpi_mensual AS
WITH b AS (
  SELECT corte_id, mes, periodo, moneda, SUM(real_bruto) AS bruto, SUM(ajustes) AS ajustes,
    SUM(ajustes_tardios) AS tardios, SUM(pb) AS pb,
    SUM(IF(grupo_clasificacion = 'No discrecional', real_neto, CAST(0 AS NUMERIC))) AS neto_no_disc
  FROM {bi}.v_kpi_base GROUP BY corte_id, mes, periodo, moneda)
SELECT corte_id, mes, periodo, moneda,
  bruto AS k1_ejecucion_bruta,
  ajustes AS k2_ajustes_mes,
  bruto - ajustes AS k2_ejecucion_neta,
  SUM(bruto - ajustes) OVER (PARTITION BY corte_id, moneda ORDER BY mes
                             ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS k3_num_neto_acum,
  SUM(pb) OVER (PARTITION BY corte_id, moneda ORDER BY mes
                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS k3_den_pb_acum,
  SAFE_DIVIDE(SUM(bruto - ajustes) OVER (PARTITION BY corte_id, moneda ORDER BY mes
                                         ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW),
              SUM(pb) OVER (PARTITION BY corte_id, moneda ORDER BY mes
                            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)) AS k3_avance_acum,
  LAG(bruto - ajustes) OVER (PARTITION BY corte_id, moneda ORDER BY mes) AS k4_neto_mes_anterior,
  SAFE_DIVIDE((bruto - ajustes) - LAG(bruto - ajustes) OVER (PARTITION BY corte_id, moneda ORDER BY mes),
              LAG(bruto - ajustes) OVER (PARTITION BY corte_id, moneda ORDER BY mes)) AS k4_variacion_mensual,
  tardios AS k5_num_ajustes_tardios, bruto AS k5_den_bruto, SAFE_DIVIDE(tardios, bruto) AS k5_tasa_ajuste_tardio,
  neto_no_disc AS k6_num_neto_no_discrecional, bruto - ajustes AS k6_den_neto,
  SAFE_DIVIDE(neto_no_disc, bruto - ajustes) AS k6_participacion_no_discrecional
FROM b;

-- Comparación entre cortes publicados (P4 y vista diagnóstica).
CREATE OR REPLACE VIEW {bi}.v_kpi_historial AS
WITH c AS (SELECT corte_id, seq, ts_publicacion FROM {curated}.cortes_publicados),
ult AS (SELECT f.corte_id, MAX(f.mes) AS mes_max FROM {curated}.fact_ejecucion f
        JOIN c ON f.corte_id = c.corte_id GROUP BY f.corte_id),
u AS (
  SELECT f.corte_id, f.mes, f.moneda, f.monto_real AS bruto, CAST(0 AS NUMERIC) AS ajustes
  FROM {curated}.fact_ejecucion f JOIN c ON f.corte_id = c.corte_id
  UNION ALL
  SELECT a.corte_id, a.mes, a.moneda, CAST(0 AS NUMERIC), a.importe
  FROM {curated}.fact_ajuste a JOIN c ON a.corte_id = c.corte_id)
SELECT u.corte_id, c.seq AS orden_corte, c.ts_publicacion, u.mes, FORMAT_DATE('%Y-%m', u.mes) AS periodo,
  u.moneda, SUM(u.bruto) AS k1_ejecucion_bruta, SUM(u.ajustes) AS ajustes,
  SUM(u.bruto) - SUM(u.ajustes) AS k2_ejecucion_neta
FROM u JOIN c ON c.corte_id = u.corte_id JOIN ult ON ult.corte_id = u.corte_id
WHERE u.mes <= ult.mes_max
GROUP BY u.corte_id, c.seq, c.ts_publicacion, u.mes, u.moneda;

CREATE OR REPLACE VIEW {bi}.v_ejecucion_detalle AS
SELECT f.corte_id, f.oi, d.nombre_proyecto, f.mes, FORMAT_DATE('%Y-%m', f.mes) AS periodo, f.moneda,
  f.frente, f.sociedad, f.clasificacion_historica, d.clasificacion AS clasificacion_actual,
  f.monto_real, f.version_registro, f.lote_origen, f.es_tardio
FROM {curated}.fact_ejecucion f
JOIN {curated}.corte_publicado p ON f.corte_id = p.corte_id
LEFT JOIN {curated}.dim_oi d ON d.corte_id = f.corte_id AND d.oi = f.oi AND d.es_actual;

CREATE OR REPLACE VIEW {bi}.v_ajustes_detalle AS
SELECT f.corte_id, f.evento_id, f.oi, d.nombre_proyecto, f.fecha_evento, f.mes,
  FORMAT_DATE('%Y-%m', f.mes) AS periodo, f.tipo_ajuste, f.moneda, f.frente, f.sociedad,
  f.clasificacion_historica, d.clasificacion AS clasificacion_actual, f.importe, f.lote_origen, f.es_tardio
FROM {curated}.fact_ajuste f
JOIN {curated}.corte_publicado p ON f.corte_id = p.corte_id
LEFT JOIN {curated}.dim_oi d ON d.corte_id = f.corte_id AND d.oi = f.oi AND d.es_actual;

-- Períodos revisados: meses del corte publicado que recibieron registros después de su primera publicación.
CREATE OR REPLACE VIEW {bi}.v_periodos_revisados AS
SELECT x.corte_id, x.mes, FORMAT_DATE('%Y-%m', x.mes) AS periodo, x.hecho, x.lote_origen, x.moneda,
  COUNT(*) AS registros, SUM(x.importe) AS importe
FROM (
  SELECT f.corte_id, f.mes, 'ejecucion' AS hecho, f.lote_origen, f.moneda, f.monto_real AS importe
  FROM {curated}.fact_ejecucion f JOIN {curated}.corte_publicado p ON f.corte_id = p.corte_id WHERE f.es_tardio
  UNION ALL
  SELECT a.corte_id, a.mes, 'ajuste', a.lote_origen, a.moneda, a.importe
  FROM {curated}.fact_ajuste a JOIN {curated}.corte_publicado p ON a.corte_id = p.corte_id WHERE a.es_tardio) x
GROUP BY x.corte_id, x.mes, x.hecho, x.lote_origen, x.moneda;

-- Registros que explican la diferencia entre el corte publicado y el anterior.
CREATE OR REPLACE VIEW {bi}.v_cambios_ultimo_corte AS
WITH o AS (SELECT corte_id, ROW_NUMBER() OVER (ORDER BY seq DESC) AS rn FROM {curated}.cortes_publicados),
act AS (SELECT corte_id FROM o WHERE rn = 1),
ant AS (SELECT corte_id FROM o WHERE rn = 2),
ea AS (SELECT CONCAT(f.oi, '|', FORMAT_DATE('%Y-%m', f.mes)) AS clave, f.mes, f.moneda, f.monto_real AS importe
       FROM {curated}.fact_ejecucion f JOIN act ON f.corte_id = act.corte_id),
eb AS (SELECT CONCAT(f.oi, '|', FORMAT_DATE('%Y-%m', f.mes)) AS clave, f.mes, f.moneda, f.monto_real AS importe
       FROM {curated}.fact_ejecucion f JOIN ant ON f.corte_id = ant.corte_id),
aa AS (SELECT f.evento_id AS clave, f.mes, f.moneda, f.importe FROM {curated}.fact_ajuste f JOIN act ON f.corte_id = act.corte_id),
ab AS (SELECT f.evento_id AS clave, f.mes, f.moneda, f.importe FROM {curated}.fact_ajuste f JOIN ant ON f.corte_id = ant.corte_id)
SELECT 'ejecucion' AS hecho, COALESCE(ea.clave, eb.clave) AS clave, COALESCE(ea.mes, eb.mes) AS mes,
  COALESCE(ea.moneda, eb.moneda) AS moneda, eb.importe AS importe_corte_anterior, ea.importe AS importe_corte_actual,
  CASE WHEN eb.clave IS NULL THEN 'NUEVO' WHEN ea.clave IS NULL THEN 'RETIRADO' ELSE 'ACTUALIZADO' END AS tipo_cambio,
  (SELECT corte_id FROM ant) AS corte_anterior, (SELECT corte_id FROM act) AS corte_actual
FROM ea FULL OUTER JOIN eb ON ea.clave = eb.clave
WHERE ea.clave IS NULL OR eb.clave IS NULL OR ea.importe <> eb.importe
UNION ALL
SELECT 'ajuste', COALESCE(aa.clave, ab.clave), COALESCE(aa.mes, ab.mes), COALESCE(aa.moneda, ab.moneda),
  ab.importe, aa.importe,
  CASE WHEN ab.clave IS NULL THEN 'NUEVO' WHEN aa.clave IS NULL THEN 'RETIRADO' ELSE 'ACTUALIZADO' END,
  (SELECT corte_id FROM ant), (SELECT corte_id FROM act)
FROM aa FULL OUTER JOIN ab ON aa.clave = ab.clave
WHERE aa.clave IS NULL OR ab.clave IS NULL OR aa.importe <> ab.importe;
