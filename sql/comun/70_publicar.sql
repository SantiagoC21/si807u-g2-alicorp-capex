-- PC3 G2 · Publicación atómica del corte.
-- Todas las vistas BI filtran por {curated}.corte_publicado. Reemplazar esa tabla de una fila es
-- una sola sentencia DDL: las consultas ven el corte anterior o el nuevo, nunca una mezcla.
-- El historial se agrega después; solo lo usan las vistas de comparación entre cortes.

CREATE OR REPLACE TABLE {curated}.corte_publicado AS
SELECT '{corte}' AS corte_id, TIMESTAMP '{ts}' AS ts_publicacion, '{lotes}' AS lotes,
       '{hash}' AS estado_hash, CAST({seq} AS INT64) AS seq;

CREATE OR REPLACE TABLE {curated}.cortes_publicados AS
SELECT * FROM {curated}.cortes_publicados WHERE corte_id <> '{corte}'
UNION ALL
SELECT '{corte}' AS corte_id, TIMESTAMP '{ts}' AS ts_publicacion, '{lotes}' AS lotes,
       '{hash}' AS estado_hash, CAST({seq} AS INT64) AS seq;
