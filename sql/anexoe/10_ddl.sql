-- PC3 G2 · Anexo E · DDL de curated (todas las tablas guardan una instantánea por corte_id).

CREATE TABLE IF NOT EXISTS {curated}.dim_sede (
  corte_id STRING, sk_sede INT64, sede STRING, region STRING,
  vigente_desde DATE, vigente_hasta DATE, es_actual BOOL);

CREATE TABLE IF NOT EXISTS {curated}.dim_producto (corte_id STRING, sk_producto INT64, producto STRING);

CREATE TABLE IF NOT EXISTS {curated}.dim_canal (corte_id STRING, sk_canal INT64, canal STRING);

-- Hecho 1. Grano: una línea de venta válida en su versión vigente (máxima versión válida).
CREATE TABLE IF NOT EXISTS {curated}.fact_ventas (
  corte_id STRING, linea_venta STRING, version INT64, fecha_venta DATE, mes DATE,
  sk_sede INT64, sede STRING, region_historica STRING, sk_producto INT64, producto STRING,
  sk_canal INT64, canal STRING, importe NUMERIC, lote_origen STRING, seq_origen INT64, es_tardio BOOL);

-- Hecho 2. Grano: un evento de devolución válido, en su propia fecha de negocio.
CREATE TABLE IF NOT EXISTS {curated}.fact_devoluciones (
  corte_id STRING, evento STRING, linea_venta STRING, fecha_devolucion DATE, mes DATE,
  sk_sede INT64, sede STRING, region_historica STRING, sk_producto INT64, producto STRING,
  sk_canal INT64, canal STRING, importe NUMERIC, lote_origen STRING, seq_origen INT64, es_tardio BOOL);
