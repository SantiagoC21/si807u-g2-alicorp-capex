-- PC3 G2 · Prueba de granularidad (caso propio), corte publicado.
-- Correcto: cada hecho se agrega por separado a OI x mes y luego se combina.
-- Incorrecto (a propósito): unir filas de detalle de ejecución (OI x mes) con ajustes (evento) por las dimensiones
-- comunes mes, moneda y frente antes de agregar: cada fila de un hecho se repite por cada fila del otro.
WITH p AS (SELECT corte_id FROM {curated}.corte_publicado),
e AS (SELECT f.oi, f.mes, f.moneda, f.frente, f.monto_real FROM {curated}.fact_ejecucion f JOIN p ON f.corte_id = p.corte_id),
a AS (SELECT f.oi, f.mes, f.moneda, f.frente, f.importe FROM {curated}.fact_ajuste f JOIN p ON f.corte_id = p.corte_id),
correcto AS (
  SELECT x.moneda, SUM(x.bruto) AS bruto, SUM(x.ajustes) AS ajustes FROM (
    SELECT moneda, SUM(monto_real) AS bruto, CAST(0 AS NUMERIC) AS ajustes FROM e GROUP BY moneda
    UNION ALL
    SELECT moneda, CAST(0 AS NUMERIC), SUM(importe) FROM a GROUP BY moneda) x
  GROUP BY x.moneda),
incorrecto AS (
  SELECT e.moneda, SUM(e.monto_real) AS bruto_unido, SUM(a.importe) AS ajustes_unidos
  FROM e LEFT JOIN a ON a.frente = e.frente AND a.mes = e.mes AND a.moneda = e.moneda
  GROUP BY e.moneda)
SELECT c.moneda, c.bruto AS bruto_correcto, i.bruto_unido AS bruto_si_se_une_antes,
  i.bruto_unido - c.bruto AS sobreconteo_bruto, c.ajustes AS ajustes_correctos, i.ajustes_unidos,
  c.bruto - c.ajustes AS neto_correcto
FROM correcto c JOIN incorrecto i ON i.moneda = c.moneda
ORDER BY c.moneda
