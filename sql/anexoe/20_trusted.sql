-- PC3 G2 · Anexo E · Capa trusted.
-- Se reconstruye completa en cada intento a partir de raw (archivos con contrato válido y seq <= {seq}).
-- Así el resultado es idempotente: reenviar un archivo no cambia el estado.

-- ---------- Sedes ----------
CREATE OR REPLACE TABLE {trusted}.sedes_validacion AS
SELECT p.*,
  CASE
    WHEN p.sede IS NULL OR p.region IS NULL OR p.vigente_desde IS NULL
      THEN 'COMPLETITUD: campo obligatorio vacío o con tipo inválido'
    WHEN p.vigente_hasta IS NOT NULL AND p.vigente_hasta <= p.vigente_desde
      THEN 'DOMINIO: vigencia final no posterior a la inicial'
    ELSE NULL END AS motivo_rechazo
FROM (
  SELECT r.seq, r.lote_id, r.intento_id, r.nro_linea, r.linea,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(0)]), '') AS sede,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(1)]), '') AS region,
    SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(2)]), '') AS DATE) AS vigente_desde,
    SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(3)]), '') AS DATE) AS vigente_hasta
  FROM {raw}.sedes_lineas r
  WHERE r.contrato_ok AND r.nro_linea > 1 AND r.seq <= {seq}
    AND r.seq NOT IN (SELECT seq FROM {control}.bitacora WHERE evento = 'NO_PUBLICADO')
) p;

CREATE OR REPLACE TABLE {trusted}.sedes AS
SELECT * FROM {trusted}.sedes_validacion
WHERE motivo_rechazo IS NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY sede, vigente_desde ORDER BY seq, nro_linea) = 1;

-- Historia SCD tipo 2: inicio incluido, fin excluido. Si el origen no trae fin, se toma el inicio siguiente.
CREATE OR REPLACE TABLE {trusted}.sedes_scd AS
SELECT sede, region, vigente_desde,
  COALESCE(vigente_hasta, LEAD(vigente_desde) OVER (PARTITION BY sede ORDER BY vigente_desde)) AS vigente_hasta
FROM {trusted}.sedes;

-- ---------- Ventas ----------
CREATE OR REPLACE TABLE {trusted}.ventas_validacion AS
SELECT p.*,
  CASE
    WHEN p.linea_venta IS NULL OR p.fecha_venta IS NULL OR p.sede IS NULL OR p.producto IS NULL
         OR p.canal IS NULL OR p.version IS NULL OR p.importe IS NULL
      THEN 'COMPLETITUD: campo obligatorio vacío o con tipo inválido'
    WHEN p.importe <= 0 THEN 'DOMINIO: importe <= 0'
    WHEN p.version < 1 THEN 'DOMINIO: version < 1'
    WHEN p.canal NOT IN ('WEB', 'TIENDA') THEN 'DOMINIO: canal fuera de dominio'
    WHEN s.sede IS NULL OR p.fecha_venta < s.desde OR p.fecha_venta >= s.hasta
      THEN 'INTEGRIDAD: sede sin vigencia a la fecha de venta'
    WHEN p.fecha_venta > m.fecha_llegada THEN 'OPORTUNIDAD: fecha de venta posterior a la llegada del lote'
    ELSE NULL END AS motivo_rechazo
FROM (
  SELECT r.seq, r.lote_id, r.intento_id, r.nro_linea, r.linea,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(0)]), '') AS linea_venta,
    SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(1)]), '') AS DATE) AS fecha_venta,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(2)]), '') AS sede,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(3)]), '') AS producto,
    NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(4)]), '') AS canal,
    SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(5)]), '') AS INT64) AS version,
    SAFE_CAST(NULLIF(TRIM(SPLIT(r.linea, ',')[SAFE_OFFSET(6)]), '') AS NUMERIC) AS importe
  FROM {raw}.ventas_lineas r
  WHERE r.contrato_ok AND r.nro_linea > 1 AND r.seq <= {seq}
    AND r.seq NOT IN (SELECT seq FROM {control}.bitacora WHERE evento = 'NO_PUBLICADO')
) p
LEFT JOIN (
  SELECT sede, MIN(vigente_desde) AS desde, MAX(COALESCE(vigente_hasta, DATE '9999-12-31')) AS hasta
  FROM {trusted}.sedes_scd GROUP BY sede
) s ON s.sede = p.sede
LEFT JOIN {control}.lote_meta m ON m.lote_id = p.lote_id;

-- Máxima versión válida por línea; con igual versión gana el primero recibido.
CREATE OR REPLACE TABLE {trusted}.ventas AS
SELECT * FROM {trusted}.ventas_validacion
WHERE motivo_rechazo IS NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY linea_venta ORDER BY version DESC, seq, nro_linea) = 1;

-- ---------- Devoluciones ----------
CREATE OR REPLACE TABLE {trusted}.devoluciones_validacion AS
SELECT p.*,
  CASE
    WHEN p.evento IS NULL OR p.linea_venta IS NULL OR p.fecha_devolucion IS NULL OR p.importe IS NULL
      THEN 'COMPLETITUD: campo obligatorio vacío o con tipo inválido'
    WHEN p.importe <= 0 THEN 'DOMINIO: importe <= 0'
    WHEN v.linea_venta IS NULL THEN 'INTEGRIDAD: la devolución no referencia una línea de venta válida'
    WHEN p.fecha_devolucion < v.fecha_venta THEN 'DOMINIO: devolución anterior a la venta'
    WHEN p.fecha_devolucion > m.fecha_llegada THEN 'OPORTUNIDAD: fecha de devolución posterior a la llegada del lote'
    ELSE NULL END AS motivo_rechazo
FROM (
  SELECT r.seq, r.lote_id, r.intento_id, r.nro_linea, r.linea,
    JSON_VALUE(r.linea, '$.evento') AS evento,
    JSON_VALUE(r.linea, '$.linea') AS linea_venta,
    SAFE_CAST(JSON_VALUE(r.linea, '$.fecha_devolucion') AS DATE) AS fecha_devolucion,
    SAFE_CAST(JSON_VALUE(r.linea, '$.importe') AS NUMERIC) AS importe
  FROM {raw}.devoluciones_lineas r
  WHERE r.contrato_ok AND r.seq <= {seq}
    AND r.seq NOT IN (SELECT seq FROM {control}.bitacora WHERE evento = 'NO_PUBLICADO')
) p
LEFT JOIN {trusted}.ventas v ON v.linea_venta = p.linea_venta
LEFT JOIN {control}.lote_meta m ON m.lote_id = p.lote_id;

CREATE OR REPLACE TABLE {trusted}.devoluciones AS
SELECT * FROM {trusted}.devoluciones_validacion
WHERE motivo_rechazo IS NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY evento ORDER BY seq, nro_linea) = 1;
