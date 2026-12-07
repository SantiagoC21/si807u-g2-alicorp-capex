-- PC3 G2 · Anexo E · Prueba de granularidad (corte publicado).
-- Correcto: ventas y devoluciones se agregan por separado. Incorrecto: unir línea con devoluciones antes de sumar.
WITH p AS (SELECT corte_id FROM {curated}.corte_publicado),
v AS (SELECT f.linea_venta, f.importe FROM {curated}.fact_ventas f JOIN p ON f.corte_id = p.corte_id),
d AS (SELECT f.linea_venta, f.importe FROM {curated}.fact_devoluciones f JOIN p ON f.corte_id = p.corte_id)
SELECT
  (SELECT SUM(importe) FROM v) AS bruto_correcto,
  (SELECT SUM(importe) FROM d) AS devuelto_correcto,
  (SELECT SUM(v.importe) FROM v LEFT JOIN d ON d.linea_venta = v.linea_venta) AS bruto_si_se_une_antes,
  (SELECT SUM(v.importe) FROM v LEFT JOIN d ON d.linea_venta = v.linea_venta) - (SELECT SUM(importe) FROM v) AS sobreconteo
