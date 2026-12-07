-- PC4 · SI807U · Grupo 2 · Paso 4a · Dos ejes de tiempo para dim_oi (versión 1.0).
-- Eje de NEGOCIO: vigente_desde (incluido) .. vigente_hasta (excluido; NULL = abierta).
-- Eje de CONOCIMIENTO: desde qué corte PUBLICADO se conoce cada versión del catálogo y hasta cuál
-- (excluido; NULL = se conoce en el último corte publicado).
-- Una versión = OI + vigente_desde + huella de atributos (incluye vigente_hasta). Si una rectificación cambia
-- la clasificación o el fin de vigencia, nace una versión nueva y la anterior deja de conocerse en ese corte.
-- Solo cuentan los cortes de cortes_publicados: las filas de un candidato no publicado nunca entran al eje.

CREATE OR REPLACE VIEW {curated}.v_dim_oi_bitemporal AS
WITH cortes AS (
  SELECT corte_id, seq, ts_publicacion,
    ROW_NUMBER() OVER (ORDER BY seq) AS orden,
    LEAD(corte_id) OVER (ORDER BY seq) AS corte_sig,
    LEAD(seq) OVER (ORDER BY seq) AS seq_sig,
    LEAD(ts_publicacion) OVER (ORDER BY seq) AS ts_sig
  FROM {curated}.cortes_publicados),
versiones AS (
  SELECT d.*, c.seq, c.orden,
    TO_HEX(MD5(TO_JSON_STRING(STRUCT(d.nombre_proyecto, d.frente, d.clasificacion, d.tipo_objetivo,
      d.sociedad, d.pais, d.tipo_inversion, d.estado, d.prioridad, d.area_solicitante, d.moneda,
      d.vigente_hasta)))) AS huella_version
  FROM {curated}.dim_oi d
  JOIN cortes c ON c.corte_id = d.corte_id),
agrupadas AS (
  SELECT oi, vigente_desde, huella_version,
    ANY_VALUE(sk_oi) AS sk_oi, ANY_VALUE(nombre_proyecto) AS nombre_proyecto, ANY_VALUE(frente) AS frente,
    ANY_VALUE(clasificacion) AS clasificacion, ANY_VALUE(grupo_clasificacion) AS grupo_clasificacion,
    ANY_VALUE(tipo_objetivo) AS tipo_objetivo, ANY_VALUE(sociedad) AS sociedad, ANY_VALUE(pais) AS pais,
    ANY_VALUE(tipo_inversion) AS tipo_inversion, ANY_VALUE(estado) AS estado,
    ANY_VALUE(prioridad) AS prioridad, ANY_VALUE(area_solicitante) AS area_solicitante,
    ANY_VALUE(moneda) AS moneda, ANY_VALUE(vigente_hasta) AS vigente_hasta,
    MIN(seq) AS seq_desde, MAX(seq) AS seq_ultimo,
    MIN(orden) AS orden_desde, MAX(orden) AS orden_ultimo, COUNT(*) AS n_cortes
  FROM versiones
  GROUP BY oi, vigente_desde, huella_version)
SELECT a.oi, a.sk_oi, a.huella_version,
  a.nombre_proyecto, a.frente, a.clasificacion, a.grupo_clasificacion, a.tipo_objetivo, a.sociedad,
  a.pais, a.tipo_inversion, a.estado, a.prioridad, a.area_solicitante, a.moneda,
  a.vigente_desde, a.vigente_hasta, a.vigente_hasta IS NULL AS abierta_en_negocio,
  cd.corte_id AS conocido_desde_corte, a.seq_desde AS conocido_desde_seq, cd.ts_publicacion AS conocido_desde_ts,
  cu.corte_sig AS conocido_hasta_corte, cu.seq_sig AS conocido_hasta_seq, cu.ts_sig AS conocido_hasta_ts,
  cu.corte_sig IS NULL AS conocida_en_ultimo_corte,
  a.n_cortes = a.orden_ultimo - a.orden_desde + 1 AS conocimiento_continuo
FROM agrupadas a
JOIN cortes cd ON cd.seq = a.seq_desde
JOIN cortes cu ON cu.seq = a.seq_ultimo;

-- Catálogo tal como se conocía en un corte publicado (estado anterior a una rectificación = corte previo).
CREATE OR REPLACE TABLE FUNCTION {curated}.tf_catalogo_conocido(p_corte STRING) AS
SELECT v.*
FROM {curated}.v_dim_oi_bitemporal v
JOIN {curated}.cortes_publicados c ON c.corte_id = p_corte
WHERE v.conocido_desde_seq <= c.seq
  AND (v.conocido_hasta_seq IS NULL OR c.seq < v.conocido_hasta_seq);

-- Hechos de ejecución de un corte atribuidos con el catálogo conocido en otro corte, por fecha de negocio (mes).
-- n_versiones_aplicables debe ser 1: 0 = sin versión vigente, >1 = vigencias solapadas (la fila se repite).
CREATE OR REPLACE TABLE FUNCTION {curated}.tf_ejecucion_atribuida(p_corte_hechos STRING, p_corte_catalogo STRING) AS
WITH h AS (
  SELECT * FROM {curated}.fact_ejecucion WHERE corte_id = p_corte_hechos),
m AS (
  SELECT h.oi, h.mes, h.anio, h.nro_mes, h.moneda, h.monto_real, h.version_registro, h.lote_origen, h.es_tardio,
    h.clasificacion_historica AS clasificacion_en_corte_hechos,
    c.sk_oi, c.clasificacion AS clasificacion_atribuida, c.frente, c.sociedad,
    c.vigente_desde, c.vigente_hasta, c.conocido_desde_corte
  FROM h
  LEFT JOIN {curated}.tf_catalogo_conocido(p_corte_catalogo) c
    ON c.oi = h.oi AND h.mes >= c.vigente_desde AND (c.vigente_hasta IS NULL OR h.mes < c.vigente_hasta))
SELECT p_corte_hechos AS corte_hechos, p_corte_catalogo AS corte_catalogo, m.*,
  COUNT(m.vigente_desde) OVER (PARTITION BY m.oi, m.mes) AS n_versiones_aplicables
FROM m;

-- Lo mismo para los ajustes: su fecha de negocio es fecha_evento.
CREATE OR REPLACE TABLE FUNCTION {curated}.tf_ajuste_atribuido(p_corte_hechos STRING, p_corte_catalogo STRING) AS
WITH h AS (
  SELECT * FROM {curated}.fact_ajuste WHERE corte_id = p_corte_hechos),
m AS (
  SELECT h.evento_id, h.oi, h.fecha_evento, h.mes, h.tipo_ajuste, h.moneda, h.importe, h.lote_origen, h.es_tardio,
    h.clasificacion_historica AS clasificacion_en_corte_hechos,
    c.sk_oi, c.clasificacion AS clasificacion_atribuida, c.frente, c.sociedad,
    c.vigente_desde, c.vigente_hasta, c.conocido_desde_corte
  FROM h
  LEFT JOIN {curated}.tf_catalogo_conocido(p_corte_catalogo) c
    ON c.oi = h.oi AND h.fecha_evento >= c.vigente_desde
   AND (c.vigente_hasta IS NULL OR h.fecha_evento < c.vigente_hasta))
SELECT p_corte_hechos AS corte_hechos, p_corte_catalogo AS corte_catalogo, m.*,
  COUNT(m.vigente_desde) OVER (PARTITION BY m.evento_id) AS n_versiones_aplicables
FROM m;
