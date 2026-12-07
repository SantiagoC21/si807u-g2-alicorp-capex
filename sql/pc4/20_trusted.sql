-- PC3 G2 · Caso propio · Capa trusted (reconstrucción completa e idempotente hasta seq {seq}).

-- ---------- F3 Catálogo de OI (SCD tipo 2) ----------
CREATE OR REPLACE TABLE {trusted}.f3_catalogo_validacion AS
SELECT p.*,
  CASE
    WHEN p.oi IS NULL OR p.nombre_proyecto IS NULL OR p.frente IS NULL OR p.clasificacion IS NULL
         OR p.tipo_objetivo IS NULL OR p.sociedad IS NULL OR p.pais IS NULL OR p.tipo_inversion IS NULL
         OR p.estado IS NULL OR p.anio_inicio IS NULL OR p.prioridad IS NULL OR p.area_solicitante IS NULL
         OR p.moneda IS NULL OR p.vigente_desde IS NULL OR p.fecha_actualizacion_origen IS NULL
      THEN 'COMPLETITUD: campo obligatorio vacío o con tipo inválido'
    WHEN p.clasificacion NOT IN ('Discrecional', 'Mitigación de riesgo', 'Obligatorio')
      THEN 'DOMINIO: clasificación fuera de dominio'
    WHEN p.moneda NOT IN ('PEN', 'USD') THEN 'DOMINIO: moneda fuera de dominio'
    WHEN p.tipo_inversion NOT IN ('PI', 'API', 'Carry') THEN 'DOMINIO: tipo de inversión fuera de dominio'
    WHEN p.fecha_actualizacion_origen > m.fecha_llegada
      THEN 'OPORTUNIDAD: actualización en origen posterior a la llegada del lote'
    WHEN p.vigente_hasta_fuente IS NOT NULL AND p.vigente_hasta_fuente <= p.vigente_desde
      THEN 'DOMINIO: vigente_hasta debe ser posterior a vigente_desde'
    ELSE NULL END AS motivo_rechazo
FROM (
  SELECT r.seq, r.lote_id, r.intento_id, r.nro_linea, r.linea,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(0)]), '') AS oi,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(1)]), '') AS nombre_proyecto,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(2)]), '') AS frente,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(3)]), '') AS clasificacion,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(4)]), '') AS tipo_objetivo,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(5)]), '') AS sociedad,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(6)]), '') AS pais,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(7)]), '') AS tipo_inversion,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(8)]), '') AS estado,
    SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(9)]), '') AS INT64) AS anio_inicio,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(10)]), '') AS prioridad,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(11)]), '') AS area_solicitante,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(12)]), '') AS moneda,
    SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(13)]), '') AS DATE) AS vigente_desde,
    SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(14)]), '') AS DATE) AS fecha_actualizacion_origen,
        SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(15)]), '') AS DATE) AS vigente_hasta_fuente	
  FROM {raw}.f3_catalogo_lineas r
  WHERE r.contrato_ok AND r.nro_linea > 1 AND (r.seq <= {seq_base} OR r.seq = {seq})
    AND r.seq NOT IN (SELECT seq FROM {control}.bitacora WHERE evento = 'NO_PUBLICADO')
) p
LEFT JOIN {control}.lote_meta m ON m.lote_id = p.lote_id;

-- PC4: misma OI, vigente_desde y fecha_actualizacion_origen con contenido distinto = CONFLICTO (no gana el primero).

-- PC4: misma OI, vigente_desde y fecha_actualizacion_origen con contenido distinto = CONFLICTO (no gana el primero).
CREATE OR REPLACE TABLE {trusted}.f3_catalogo_validacion AS
SELECT * EXCEPT (motivo_rechazo, min_linea_valida, max_linea_valida),
  COALESCE(motivo_rechazo, IF(min_linea_valida <> max_linea_valida,
    'CONFLICTO: misma clave y versión con contenido distinto', NULL)) AS motivo_rechazo
FROM (
  SELECT *,
    MIN(IF(motivo_rechazo IS NULL, linea, NULL)) OVER w AS min_linea_valida,
    MAX(IF(motivo_rechazo IS NULL, linea, NULL)) OVER w AS max_linea_valida
  FROM {trusted}.f3_catalogo_validacion
  WINDOW w AS (PARTITION BY oi, vigente_desde, fecha_actualizacion_origen));

CREATE OR REPLACE TABLE {trusted}.f3_catalogo AS
SELECT * FROM {trusted}.f3_catalogo_validacion
WHERE motivo_rechazo IS NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY oi, vigente_desde
                           ORDER BY fecha_actualizacion_origen DESC, seq, nro_linea) = 1;

-- PC4: si la fuente informa vigente_hasta se usa; si no, termina donde empieza la versión siguiente.
-- Un fin explícito puede crear solapamientos: los detecta el control BLOQUEANTE de vigencias.
CREATE OR REPLACE TABLE {trusted}.oi_scd AS
SELECT oi, nombre_proyecto, frente, clasificacion, tipo_objetivo, sociedad, pais, tipo_inversion, estado,
  prioridad, area_solicitante, moneda, vigente_desde,
  COALESCE(vigente_hasta_fuente, LEAD(vigente_desde) OVER (PARTITION BY oi ORDER BY vigente_desde)) AS vigente_hasta
FROM {trusted}.f3_catalogo;


-- ---------- F4 PB 2026 ----------
CREATE OR REPLACE TABLE {trusted}.f4_pb_validacion AS
SELECT p.*,
  CASE
    WHEN p.oi IS NULL OR p.anio IS NULL OR p.nro_mes IS NULL OR p.monto_pb IS NULL OR p.version IS NULL
      THEN 'COMPLETITUD: campo obligatorio vacío o con tipo inválido'
    WHEN p.nro_mes NOT BETWEEN 1 AND 13 THEN 'DOMINIO: nro_mes fuera de 1..13'
    WHEN p.monto_pb < 0 THEN 'DOMINIO: monto_pb negativo'
    WHEN c.oi IS NULL THEN 'INTEGRIDAD: OI inexistente en el catálogo'
    ELSE NULL END AS motivo_rechazo
FROM (
  SELECT r.seq, r.lote_id, r.intento_id, r.nro_linea, r.linea,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(0)]), '') AS oi,
    SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(1)]), '') AS INT64) AS anio,
    SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(2)]), '') AS INT64) AS nro_mes,
    SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(3)]), '') AS NUMERIC) AS monto_pb,
    SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(4)]), '') AS INT64) AS version
  FROM {raw}.f4_pb_lineas r
  WHERE r.contrato_ok AND r.nro_linea > 1 AND (r.seq <= {seq_base} OR r.seq = {seq})
    AND r.seq NOT IN (SELECT seq FROM {control}.bitacora WHERE evento = 'NO_PUBLICADO')
) p
LEFT JOIN (SELECT DISTINCT oi FROM {trusted}.oi_scd) c ON c.oi = p.oi;

-- PC4: misma clave y versión con contenido distinto = CONFLICTO (no gana el primero).
CREATE OR REPLACE TABLE {trusted}.f4_pb_validacion AS
SELECT * EXCEPT (motivo_rechazo, min_linea_valida, max_linea_valida),
  COALESCE(motivo_rechazo, IF(min_linea_valida <> max_linea_valida,
    'CONFLICTO: misma clave y versión con contenido distinto', NULL)) AS motivo_rechazo
FROM (
  SELECT *,
    MIN(IF(motivo_rechazo IS NULL, linea, NULL)) OVER w AS min_linea_valida,
    MAX(IF(motivo_rechazo IS NULL, linea, NULL)) OVER w AS max_linea_valida
  FROM {trusted}.f4_pb_validacion
  WINDOW w AS (PARTITION BY oi, anio, nro_mes, version));

CREATE OR REPLACE TABLE {trusted}.f4_pb AS
SELECT * FROM {trusted}.f4_pb_validacion
WHERE motivo_rechazo IS NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY oi, anio, nro_mes ORDER BY version DESC, seq, nro_linea) = 1;

-- ---------- F1 Ejecución real mensual ----------
CREATE OR REPLACE TABLE {trusted}.f1_real_validacion AS
SELECT p.*,
  CASE
    WHEN p.oi IS NULL OR p.anio IS NULL OR p.nro_mes IS NULL OR p.monto IS NULL OR p.version IS NULL
         OR p.fecha_actualizacion_origen IS NULL
      THEN 'COMPLETITUD: campo obligatorio vacío o con tipo inválido'
    WHEN p.anio <> 2026 OR p.nro_mes NOT BETWEEN 1 AND 12 THEN 'DOMINIO: período fuera de 2026-01..2026-12'
    WHEN p.monto < 0 THEN 'DOMINIO: monto negativo'
    WHEN p.version < 1 THEN 'DOMINIO: version < 1'
    WHEN c.oi IS NULL OR p.fecha_mes < c.desde THEN 'INTEGRIDAD: OI inexistente en el catálogo a la fecha'
    WHEN p.fecha_mes > m.fecha_llegada OR p.fecha_actualizacion_origen > m.fecha_llegada
      THEN 'OPORTUNIDAD: período o actualización posterior a la llegada del lote'
    ELSE NULL END AS motivo_rechazo
FROM (
  SELECT q.*, CASE WHEN q.anio = 2026 AND q.nro_mes BETWEEN 1 AND 12 THEN DATE(q.anio, q.nro_mes, 1) END AS fecha_mes
  FROM (
    SELECT r.seq, r.lote_id, r.intento_id, r.nro_linea, r.linea,
      NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(0)]), '') AS oi,
      SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(1)]), '') AS INT64) AS anio,
      SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(2)]), '') AS INT64) AS nro_mes,
      SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(3)]), '') AS NUMERIC) AS monto,
      SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(4)]), '') AS INT64) AS version,
      SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(5)]), '') AS DATE) AS fecha_actualizacion_origen
    FROM {raw}.f1_real_lineas r
    WHERE r.contrato_ok AND r.nro_linea > 1 AND (r.seq <= {seq_base} OR r.seq = {seq})
    AND r.seq NOT IN (SELECT seq FROM {control}.bitacora WHERE evento = 'NO_PUBLICADO')
  ) q
) p
LEFT JOIN (SELECT oi, MIN(vigente_desde) AS desde FROM {trusted}.oi_scd GROUP BY oi) c ON c.oi = p.oi
LEFT JOIN {control}.lote_meta m ON m.lote_id = p.lote_id;

-- PC4: misma clave y versión con contenido distinto = CONFLICTO (no gana el primero).
CREATE OR REPLACE TABLE {trusted}.f1_real_validacion AS
SELECT * EXCEPT (motivo_rechazo, min_linea_valida, max_linea_valida),
  COALESCE(motivo_rechazo, IF(min_linea_valida <> max_linea_valida,
    'CONFLICTO: misma clave y versión con contenido distinto', NULL)) AS motivo_rechazo
FROM (
  SELECT *,
    MIN(IF(motivo_rechazo IS NULL, linea, NULL)) OVER w AS min_linea_valida,
    MAX(IF(motivo_rechazo IS NULL, linea, NULL)) OVER w AS max_linea_valida
  FROM {trusted}.f1_real_validacion
  WINDOW w AS (PARTITION BY oi, anio, nro_mes, version));

CREATE OR REPLACE TABLE {trusted}.f1_real AS
SELECT * FROM {trusted}.f1_real_validacion
WHERE motivo_rechazo IS NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY oi, anio, nro_mes ORDER BY version DESC, seq, nro_linea) = 1;

-- ---------- F2 Ajustes (JSON, simulado) ----------
CREATE OR REPLACE TABLE {trusted}.f2_ajustes_validacion AS
SELECT p.*,
  CASE
    WHEN p.evento_id IS NULL OR p.oi IS NULL OR p.fecha_evento IS NULL OR p.tipo_ajuste IS NULL
         OR p.importe IS NULL OR p.moneda IS NULL OR p.version IS NULL OR p.fecha_actualizacion_origen IS NULL
      THEN 'COMPLETITUD: campo obligatorio vacío o con tipo inválido'
    WHEN p.tipo_ajuste NOT IN ('REVERSION_VALORIZACION', 'RECLASIFICACION_A_GASTO', 'ANULACION_OC')
      THEN 'DOMINIO: tipo de ajuste fuera de dominio'
    WHEN p.importe <= 0 THEN 'DOMINIO: importe <= 0'
    WHEN p.version < 1 THEN 'DOMINIO: version < 1'
    WHEN s.oi IS NULL THEN 'INTEGRIDAD: OI inexistente en el catálogo a la fecha del evento'
    WHEN p.moneda <> s.moneda THEN 'DOMINIO: moneda distinta a la moneda de la OI'
    WHEN p.fecha_evento > m.fecha_llegada THEN 'OPORTUNIDAD: fecha del evento posterior a la llegada del lote'
    ELSE NULL END AS motivo_rechazo
FROM (
  SELECT r.seq, r.lote_id, r.intento_id, r.nro_linea, r.linea,
    JSON_VALUE(r.linea, '$.evento_id') AS evento_id,
    JSON_VALUE(r.linea, '$.oi') AS oi,
    SAFE_CAST(JSON_VALUE(r.linea, '$.fecha_evento') AS DATE) AS fecha_evento,
    JSON_VALUE(r.linea, '$.tipo_ajuste') AS tipo_ajuste,
    SAFE_CAST(JSON_VALUE(r.linea, '$.importe') AS NUMERIC) AS importe,
    JSON_VALUE(r.linea, '$.moneda') AS moneda,
    SAFE_CAST(JSON_VALUE(r.linea, '$.version') AS INT64) AS version,
    SAFE_CAST(JSON_VALUE(r.linea, '$.fecha_actualizacion_origen') AS DATE) AS fecha_actualizacion_origen
  FROM {raw}.f2_ajustes_lineas r
  WHERE r.contrato_ok AND (r.seq <= {seq_base} OR r.seq = {seq})
    AND r.seq NOT IN (SELECT seq FROM {control}.bitacora WHERE evento = 'NO_PUBLICADO')
) p
LEFT JOIN {trusted}.oi_scd s
  ON s.oi = p.oi AND p.fecha_evento >= s.vigente_desde
 AND (s.vigente_hasta IS NULL OR p.fecha_evento < s.vigente_hasta)
LEFT JOIN {control}.lote_meta m ON m.lote_id = p.lote_id;

-- PC4: mismo evento y versión con contenido distinto = CONFLICTO (no gana el primero).
CREATE OR REPLACE TABLE {trusted}.f2_ajustes_validacion AS
SELECT * EXCEPT (motivo_rechazo, min_linea_valida, max_linea_valida),
  COALESCE(motivo_rechazo, IF(min_linea_valida <> max_linea_valida,
    'CONFLICTO: misma clave y versión con contenido distinto', NULL)) AS motivo_rechazo
FROM (
  SELECT *,
    MIN(IF(motivo_rechazo IS NULL, linea, NULL)) OVER w AS min_linea_valida,
    MAX(IF(motivo_rechazo IS NULL, linea, NULL)) OVER w AS max_linea_valida
  FROM {trusted}.f2_ajustes_validacion
  WINDOW w AS (PARTITION BY evento_id, version));

CREATE OR REPLACE TABLE {trusted}.f2_ajustes AS
SELECT * FROM {trusted}.f2_ajustes_validacion
WHERE motivo_rechazo IS NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY evento_id ORDER BY version DESC, seq, nro_linea) = 1;




