-- PC3 G2 · DDL común a todos los espacios (control y puntero de publicación).
-- Las tablas raw <fuente>_lineas las crea el orquestador a partir de config/espacios.json.
-- Solo DDL: el sandbox de BigQuery no admite DML.

CREATE TABLE IF NOT EXISTS {control}.bitacora (
  espacio STRING, seq INT64, lote_id STRING, intento_id STRING, evento STRING,
  fuente STRING, detalle STRING, corte_id STRING, ts TIMESTAMP);

CREATE TABLE IF NOT EXISTS {control}.lote_archivo (
  espacio STRING, seq INT64, lote_id STRING, intento_id STRING, fuente STRING, archivo STRING,
  md5 STRING, md5_relectura STRING, bytes INT64, filas_datos INT64, contrato STRING,
  contrato_ok BOOL, motivo STRING, ts TIMESTAMP);

CREATE TABLE IF NOT EXISTS {control}.conciliacion (
  espacio STRING, seq INT64, lote_id STRING, intento_id STRING, fuente STRING,
  resultado STRING, detalle STRING, filas INT64, ts TIMESTAMP);

CREATE TABLE IF NOT EXISTS {control}.resultado_control (
  espacio STRING, seq INT64, lote_id STRING, intento_id STRING, corte_id STRING, control STRING,
  regla STRING, umbral STRING, observado STRING, estado STRING, severidad STRING, accion STRING,
  ts TIMESTAMP);

CREATE TABLE IF NOT EXISTS {control}.jobs (
  espacio STRING, seq INT64, lote_id STRING, intento_id STRING, paso STRING, motor STRING,
  job_id STRING, bytes_procesados INT64, bytes_facturados INT64, duracion_ms INT64,
  cache BOOL, ts TIMESTAMP);

CREATE TABLE IF NOT EXISTS {control}.pruebas (
  espacio STRING, prueba STRING, lote_id STRING, intento_id STRING, corte_publicado STRING,
  entradas STRING, consulta STRING, esperado STRING, observado STRING, estado STRING,
  evidencia STRING, ts TIMESTAMP);

CREATE TABLE IF NOT EXISTS {curated}.corte_publicado (
  corte_id STRING, ts_publicacion TIMESTAMP, lotes STRING, estado_hash STRING, seq INT64);

CREATE TABLE IF NOT EXISTS {curated}.cortes_publicados (
  corte_id STRING, ts_publicacion TIMESTAMP, lotes STRING, estado_hash STRING, seq INT64);

CREATE TABLE IF NOT EXISTS {curated}.dim_fecha (
  fecha DATE, anio INT64, nro_mes INT64, mes DATE, periodo STRING, nombre_mes STRING, dia INT64);
