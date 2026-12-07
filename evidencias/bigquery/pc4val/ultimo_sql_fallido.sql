-- PC4 G2 · Publicación condicional: el puntero solo cambia si sigue apuntando a la base del candidato.
-- Si otro candidato publicó antes, ERROR() hace fallar la sentencia completa y el puntero no cambia (BASE_OBSOLETA).
CREATE OR REPLACE TABLE g2_pc4val_curated.corte_publicado AS
SELECT IF(IFNULL((SELECT ANY_VALUE(corte_id) FROM g2_pc4val_curated.corte_publicado), '') = 'C0', 'C1_L2',
          ERROR('BASE_OBSOLETA: el candidato C1_L2 esperaba la base C0')) AS corte_id,
       TIMESTAMP '2026-11-30 19:37:00+00' AS ts_publicacion, 'L0,L2' AS lotes, 'f849d76517efa8a31aa465b1a91f42bb' AS estado_hash, CAST(3 AS INT64) AS seq