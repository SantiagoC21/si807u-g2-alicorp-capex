-- PC3 G2 · Anexo E · Capa curated: objetos candidatos del corte {corte}.
-- Cada paso reemplaza solo las filas del corte candidato, así que un reintento no duplica.
-- Mientras el puntero no cambie, ninguna vista BI lee estas filas.

-- @paso curated_dims
CREATE OR REPLACE TABLE {curated}.dim_sede AS
SELECT * FROM {curated}.dim_sede WHERE corte_id <> '{corte}'
UNION ALL
SELECT '{corte}' AS corte_id,
  FARM_FINGERPRINT(CONCAT(sede, '|', CAST(vigente_desde AS STRING))) AS sk_sede,
  sede, region, vigente_desde, vigente_hasta, vigente_hasta IS NULL AS es_actual
FROM {trusted}.sedes_scd;

CREATE OR REPLACE TABLE {curated}.dim_producto AS
SELECT * FROM {curated}.dim_producto WHERE corte_id <> '{corte}'
UNION ALL
SELECT DISTINCT '{corte}' AS corte_id, FARM_FINGERPRINT(producto) AS sk_producto, producto
FROM {trusted}.ventas;

CREATE OR REPLACE TABLE {curated}.dim_canal AS
SELECT * FROM {curated}.dim_canal WHERE corte_id <> '{corte}'
UNION ALL
SELECT DISTINCT '{corte}' AS corte_id, FARM_FINGERPRINT(canal) AS sk_canal, canal
FROM {trusted}.ventas;

-- @paso curated_h1
CREATE OR REPLACE TABLE {curated}.fact_ventas AS
SELECT * FROM {curated}.fact_ventas WHERE corte_id <> '{corte}'
UNION ALL
SELECT '{corte}' AS corte_id, v.linea_venta, v.version, v.fecha_venta,
  DATE_TRUNC(v.fecha_venta, MONTH) AS mes,
  FARM_FINGERPRINT(CONCAT(s.sede, '|', CAST(s.vigente_desde AS STRING))) AS sk_sede,
  v.sede, s.region AS region_historica,
  FARM_FINGERPRINT(v.producto) AS sk_producto, v.producto,
  FARM_FINGERPRINT(v.canal) AS sk_canal, v.canal,
  v.importe, v.lote_id AS lote_origen, v.seq AS seq_origen,
  DATE_TRUNC(v.fecha_venta, MONTH) < m.periodo_abierto AS es_tardio
FROM {trusted}.ventas v
LEFT JOIN {trusted}.sedes_scd s
  ON s.sede = v.sede AND v.fecha_venta >= s.vigente_desde
 AND (s.vigente_hasta IS NULL OR v.fecha_venta < s.vigente_hasta)
LEFT JOIN {control}.lote_meta m ON m.lote_id = v.lote_id;

-- @paso curated_h2
-- La devolución hereda sede, producto y canal de su línea; la región se toma a la fecha de devolución.
CREATE OR REPLACE TABLE {curated}.fact_devoluciones AS
SELECT * FROM {curated}.fact_devoluciones WHERE corte_id <> '{corte}'
UNION ALL
SELECT '{corte}' AS corte_id, d.evento, d.linea_venta, d.fecha_devolucion,
  DATE_TRUNC(d.fecha_devolucion, MONTH) AS mes,
  FARM_FINGERPRINT(CONCAT(s.sede, '|', CAST(s.vigente_desde AS STRING))) AS sk_sede,
  v.sede, s.region AS region_historica,
  FARM_FINGERPRINT(v.producto) AS sk_producto, v.producto,
  FARM_FINGERPRINT(v.canal) AS sk_canal, v.canal,
  d.importe, d.lote_id AS lote_origen, d.seq AS seq_origen,
  DATE_TRUNC(d.fecha_devolucion, MONTH) < m.periodo_abierto AS es_tardio
FROM {trusted}.devoluciones d
JOIN {trusted}.ventas v ON v.linea_venta = d.linea_venta
LEFT JOIN {trusted}.sedes_scd s
  ON s.sede = v.sede AND d.fecha_devolucion >= s.vigente_desde
 AND (s.vigente_hasta IS NULL OR d.fecha_devolucion < s.vigente_hasta)
LEFT JOIN {control}.lote_meta m ON m.lote_id = d.lote_id;
