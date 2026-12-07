-- PC3 G2 · Caso propio (CAPEX Alicorp) · DDL de curated. Instantánea por corte_id.

-- Dimensión conformada OI con historia SCD tipo 2 (inicio incluido, fin excluido).
CREATE TABLE IF NOT EXISTS {curated}.dim_oi (
  corte_id STRING, sk_oi INT64, oi STRING, nombre_proyecto STRING, frente STRING, clasificacion STRING,
  grupo_clasificacion STRING, tipo_objetivo STRING, sociedad STRING, pais STRING, tipo_inversion STRING,
  estado STRING, prioridad STRING, area_solicitante STRING, moneda STRING,
  vigente_desde DATE, vigente_hasta DATE, es_actual BOOL);

CREATE OR REPLACE TABLE {curated}.dim_moneda AS
SELECT 'PEN' AS moneda, 'Sol peruano' AS descripcion
UNION ALL SELECT 'USD', 'Dólar estadounidense';

CREATE OR REPLACE TABLE {curated}.dim_tipo_ajuste AS
SELECT 'REVERSION_VALORIZACION' AS tipo_ajuste, 'Reversión de una valorización ya registrada' AS descripcion
UNION ALL SELECT 'RECLASIFICACION_A_GASTO', 'Reclasificación de CAPEX a gasto operativo'
UNION ALL SELECT 'ANULACION_OC', 'Anulación de una orden de compra valorizada';

-- Hecho 1. Grano: ejecución real de una OI en un mes (versión vigente del registro de cierre).
CREATE TABLE IF NOT EXISTS {curated}.fact_ejecucion (
  corte_id STRING, oi STRING, sk_oi INT64, mes DATE, anio INT64, nro_mes INT64, moneda STRING,
  clasificacion_historica STRING, frente STRING, sociedad STRING, monto_real NUMERIC,
  version_registro INT64, lote_origen STRING, seq_origen INT64, es_tardio BOOL);

-- Hecho 2. Grano: un evento de ajuste en su propia fecha de negocio.
CREATE TABLE IF NOT EXISTS {curated}.fact_ajuste (
  corte_id STRING, evento_id STRING, oi STRING, sk_oi INT64, fecha_evento DATE, mes DATE,
  tipo_ajuste STRING, moneda STRING, clasificacion_historica STRING, frente STRING, sociedad STRING,
  importe NUMERIC, lote_origen STRING, seq_origen INT64, es_tardio BOOL);

-- Plan (PB). Grano: presupuesto de una OI en un mes (mes 13 = carry, sin fecha).
CREATE TABLE IF NOT EXISTS {curated}.fact_pb (
  corte_id STRING, oi STRING, sk_oi INT64, mes DATE, nro_mes INT64, es_carry BOOL, moneda STRING,
  clasificacion_historica STRING, frente STRING, sociedad STRING, monto_pb NUMERIC);
