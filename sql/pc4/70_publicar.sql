-- PC4 G2 · Publicación condicional: el puntero solo cambia si sigue apuntando a la base del candidato.
-- Si otro candidato publicó antes, ERROR() hace fallar la sentencia completa y el puntero no cambia (BASE_OBSOLETA).
CREATE OR REPLACE TABLE {curated}.corte_publicado AS
SELECT IF(IFNULL((SELECT ANY_VALUE(corte_id) FROM {curated}.corte_publicado), '') = '{base}', '{corte}',
          ERROR('BASE_OBSOLETA: el candidato {corte} esperaba la base {base}')) AS corte_id,
       TIMESTAMP '{ts}' AS ts_publicacion, '{lotes}' AS lotes, '{hash}' AS estado_hash, CAST({seq} AS INT64) AS seq;

CREATE OR REPLACE TABLE {curated}.cortes_publicados AS
SELECT * FROM {curated}.cortes_publicados WHERE corte_id <> '{corte}'
UNION ALL
SELECT '{corte}' AS corte_id, TIMESTAMP '{ts}' AS ts_publicacion, '{lotes}' AS lotes,
       '{hash}' AS estado_hash, CAST({seq} AS INT64) AS seq;
