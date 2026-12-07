-- PC3 G2 · Anexo E · Vistas de consumo (dataset bi). El rol BI solo tiene lectura aquí.
-- Todas leen el corte apuntado por {curated}.corte_publicado.

CREATE OR REPLACE VIEW {bi}.v_corte_publicado AS
SELECT corte_id, ts_publicacion, TIMESTAMP_SUB(ts_publicacion, INTERVAL 5 HOUR) AS publicacion_hora_lima, lotes
FROM {curated}.corte_publicado;

-- K1 = ventas brutas por mes de venta. K2 = K1 - devoluciones válidas por mes de devolución.
-- Cada hecho se agrega por separado al mes y luego se combinan (sin unir filas de detalle).
CREATE OR REPLACE VIEW {bi}.v_k_mensual AS
WITH p AS (SELECT corte_id, ts_publicacion FROM {curated}.corte_publicado),
v AS (SELECT f.mes, SUM(f.importe) AS bruto FROM {curated}.fact_ventas f
      JOIN p ON f.corte_id = p.corte_id GROUP BY f.mes),
d AS (SELECT f.mes, SUM(f.importe) AS devuelto FROM {curated}.fact_devoluciones f
      JOIN p ON f.corte_id = p.corte_id GROUP BY f.mes),
m AS (SELECT mes FROM v UNION DISTINCT SELECT mes FROM d)
SELECT p.corte_id, p.ts_publicacion, m.mes, FORMAT_DATE('%Y-%m', m.mes) AS periodo,
  COALESCE(v.bruto, 0) AS k1_bruto, COALESCE(d.devuelto, 0) AS devuelto,
  COALESCE(v.bruto, 0) - COALESCE(d.devuelto, 0) AS k2_neto
FROM m CROSS JOIN p
LEFT JOIN v ON v.mes = m.mes
LEFT JOIN d ON d.mes = m.mes;

-- Mismo cálculo para todos los cortes publicados (comparación entre cortes, P4).
CREATE OR REPLACE VIEW {bi}.v_k_historial AS
WITH c AS (SELECT corte_id, ts_publicacion, seq FROM {curated}.cortes_publicados),
v AS (SELECT f.corte_id, f.mes, SUM(f.importe) AS bruto FROM {curated}.fact_ventas f
      JOIN c ON f.corte_id = c.corte_id GROUP BY f.corte_id, f.mes),
d AS (SELECT f.corte_id, f.mes, SUM(f.importe) AS devuelto FROM {curated}.fact_devoluciones f
      JOIN c ON f.corte_id = c.corte_id GROUP BY f.corte_id, f.mes),
m AS (SELECT corte_id, mes FROM v UNION DISTINCT SELECT corte_id, mes FROM d)
SELECT m.corte_id, c.seq AS orden_corte, c.ts_publicacion, m.mes, FORMAT_DATE('%Y-%m', m.mes) AS periodo,
  COALESCE(v.bruto, 0) AS k1_bruto, COALESCE(d.devuelto, 0) AS devuelto,
  COALESCE(v.bruto, 0) - COALESCE(d.devuelto, 0) AS k2_neto
FROM m
JOIN c ON c.corte_id = m.corte_id
LEFT JOIN v ON v.corte_id = m.corte_id AND v.mes = m.mes
LEFT JOIN d ON d.corte_id = m.corte_id AND d.mes = m.mes;

CREATE OR REPLACE VIEW {bi}.v_ventas_detalle AS
SELECT f.corte_id, f.linea_venta, f.version, f.fecha_venta, f.mes, f.sede, f.region_historica,
  a.region AS region_actual, f.producto, f.canal, f.importe, f.lote_origen, f.es_tardio
FROM {curated}.fact_ventas f
JOIN {curated}.corte_publicado p ON f.corte_id = p.corte_id
LEFT JOIN {curated}.dim_sede a ON a.corte_id = f.corte_id AND a.sede = f.sede AND a.es_actual;

CREATE OR REPLACE VIEW {bi}.v_devoluciones_detalle AS
SELECT f.corte_id, f.evento, f.linea_venta, f.fecha_devolucion, f.mes, f.sede, f.region_historica,
  a.region AS region_actual, f.producto, f.canal, f.importe, f.lote_origen, f.es_tardio
FROM {curated}.fact_devoluciones f
JOIN {curated}.corte_publicado p ON f.corte_id = p.corte_id
LEFT JOIN {curated}.dim_sede a ON a.corte_id = f.corte_id AND a.sede = f.sede AND a.es_actual;

-- Registros que explican la diferencia entre el corte publicado y el anterior (vista diagnóstica).
CREATE OR REPLACE VIEW {bi}.v_cambios_ultimo_corte AS
WITH o AS (SELECT corte_id, ROW_NUMBER() OVER (ORDER BY seq DESC) AS rn FROM {curated}.cortes_publicados),
act AS (SELECT corte_id FROM o WHERE rn = 1),
ant AS (SELECT corte_id FROM o WHERE rn = 2),
va AS (SELECT f.linea_venta AS clave, f.mes, f.importe FROM {curated}.fact_ventas f JOIN act ON f.corte_id = act.corte_id),
vb AS (SELECT f.linea_venta AS clave, f.mes, f.importe FROM {curated}.fact_ventas f JOIN ant ON f.corte_id = ant.corte_id),
da AS (SELECT f.evento AS clave, f.mes, f.importe FROM {curated}.fact_devoluciones f JOIN act ON f.corte_id = act.corte_id),
db AS (SELECT f.evento AS clave, f.mes, f.importe FROM {curated}.fact_devoluciones f JOIN ant ON f.corte_id = ant.corte_id)
SELECT 'venta' AS hecho, COALESCE(va.clave, vb.clave) AS clave, COALESCE(va.mes, vb.mes) AS mes,
  vb.importe AS importe_corte_anterior, va.importe AS importe_corte_actual,
  CASE WHEN vb.clave IS NULL THEN 'NUEVO' WHEN va.clave IS NULL THEN 'RETIRADO' ELSE 'ACTUALIZADO' END AS tipo_cambio,
  (SELECT corte_id FROM ant) AS corte_anterior, (SELECT corte_id FROM act) AS corte_actual
FROM va FULL OUTER JOIN vb ON va.clave = vb.clave
WHERE va.clave IS NULL OR vb.clave IS NULL OR va.importe <> vb.importe
UNION ALL
SELECT 'devolucion', COALESCE(da.clave, db.clave), COALESCE(da.mes, db.mes), db.importe, da.importe,
  CASE WHEN db.clave IS NULL THEN 'NUEVO' WHEN da.clave IS NULL THEN 'RETIRADO' ELSE 'ACTUALIZADO' END,
  (SELECT corte_id FROM ant), (SELECT corte_id FROM act)
FROM da FULL OUTER JOIN db ON da.clave = db.clave
WHERE da.clave IS NULL OR db.clave IS NULL OR da.importe <> db.importe;
