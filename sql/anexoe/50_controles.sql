-- PC3 G2 · Anexo E · Controles sobre el corte candidato {corte} (intento seq {seq}).
-- Si un control BLOQUEANTE falla, el orquestador no mueve el puntero.
SELECT 'UNICIDAD' AS control, 'Una fila por línea de venta en el candidato' AS regla, '0 duplicados' AS umbral,
  CAST(COUNT(*) - COUNT(DISTINCT linea_venta) AS STRING) AS observado,
  IF(COUNT(*) = COUNT(DISTINCT linea_venta), 'OK', 'FALLA') AS estado, 'BLOQUEANTE' AS severidad,
  'No publicar; revisar la regla de versión' AS accion
FROM {curated}.fact_ventas WHERE corte_id = '{corte}'
UNION ALL
SELECT 'UNICIDAD', 'Una fila por evento de devolución en el candidato', '0 duplicados',
  CAST(COUNT(*) - COUNT(DISTINCT evento) AS STRING),
  IF(COUNT(*) = COUNT(DISTINCT evento), 'OK', 'FALLA'), 'BLOQUEANTE', 'No publicar'
FROM {curated}.fact_devoluciones WHERE corte_id = '{corte}'
UNION ALL
SELECT 'COMPLETITUD', 'Hechos sin sede histórica asignada (SCD)', '0 filas',
  CAST(COUNTIF(sk_sede IS NULL OR region_historica IS NULL) AS STRING),
  IF(COUNTIF(sk_sede IS NULL OR region_historica IS NULL) = 0, 'OK', 'FALLA'), 'BLOQUEANTE',
  'No publicar; revisar vigencias de sedes'
FROM (SELECT sk_sede, region_historica FROM {curated}.fact_ventas WHERE corte_id = '{corte}'
      UNION ALL
      SELECT sk_sede, region_historica FROM {curated}.fact_devoluciones WHERE corte_id = '{corte}')
UNION ALL
SELECT 'INTEGRIDAD', 'Devoluciones del candidato con línea de venta en el mismo candidato', '0 huérfanas',
  CAST(COUNTIF(v.linea_venta IS NULL) AS STRING), IF(COUNTIF(v.linea_venta IS NULL) = 0, 'OK', 'FALLA'),
  'BLOQUEANTE', 'No publicar'
FROM {curated}.fact_devoluciones d
LEFT JOIN (SELECT linea_venta FROM {curated}.fact_ventas WHERE corte_id = '{corte}') v
  ON v.linea_venta = d.linea_venta
WHERE d.corte_id = '{corte}'
UNION ALL
SELECT 'DOMINIO', 'Importes del candidato mayores que cero', '0 filas',
  CAST(COUNTIF(importe <= 0) AS STRING), IF(COUNTIF(importe <= 0) = 0, 'OK', 'FALLA'), 'BLOQUEANTE', 'No publicar'
FROM (SELECT importe FROM {curated}.fact_ventas WHERE corte_id = '{corte}'
      UNION ALL SELECT importe FROM {curated}.fact_devoluciones WHERE corte_id = '{corte}')
UNION ALL
SELECT 'DOMINIO', 'Vigencias de sede sin solapamiento', '0 solapes',
  CAST(COUNT(*) AS STRING), IF(COUNT(*) = 0, 'OK', 'FALLA'), 'BLOQUEANTE', 'No publicar; corregir catálogo'
FROM {curated}.dim_sede a
JOIN {curated}.dim_sede b
  ON a.corte_id = b.corte_id AND a.sede = b.sede AND a.vigente_desde < b.vigente_desde
 AND (a.vigente_hasta IS NULL OR a.vigente_hasta > b.vigente_desde)
WHERE a.corte_id = '{corte}'
UNION ALL
SELECT 'CONCILIACION', 'Total ventas trusted = total ventas candidato', 'diferencia 0,00',
  CAST(t.total - c.total AS STRING), IF(t.total = c.total, 'OK', 'FALLA'), 'BLOQUEANTE', 'No publicar'
FROM (SELECT COALESCE(SUM(importe), 0) AS total FROM {trusted}.ventas) t,
     (SELECT COALESCE(SUM(importe), 0) AS total FROM {curated}.fact_ventas WHERE corte_id = '{corte}') c
UNION ALL
SELECT 'CONCILIACION', 'Total devoluciones trusted = total devoluciones candidato', 'diferencia 0,00',
  CAST(t.total - c.total AS STRING), IF(t.total = c.total, 'OK', 'FALLA'), 'BLOQUEANTE', 'No publicar'
FROM (SELECT COALESCE(SUM(importe), 0) AS total FROM {trusted}.devoluciones) t,
     (SELECT COALESCE(SUM(importe), 0) AS total FROM {curated}.fact_devoluciones WHERE corte_id = '{corte}') c
UNION ALL
SELECT 'CUARENTENA', 'Filas rechazadas del intento / filas recibidas', '<= 30 %',
  CAST(COUNTIF(motivo_rechazo IS NOT NULL) AS STRING) || ' de ' || CAST(COUNT(*) AS STRING),
  IF(COUNTIF(motivo_rechazo IS NOT NULL) <= 0.30 * COUNT(*), 'OK', 'FALLA'), 'BLOQUEANTE',
  'Si se supera, el archivo se considera defectuoso y no se publica'
FROM (SELECT motivo_rechazo FROM {trusted}.ventas_validacion WHERE seq = {seq}
      UNION ALL SELECT motivo_rechazo FROM {trusted}.devoluciones_validacion WHERE seq = {seq}
      UNION ALL SELECT motivo_rechazo FROM {trusted}.sedes_validacion WHERE seq = {seq})
UNION ALL
SELECT 'OPORTUNIDAD', 'Registros del candidato con fecha de negocio en período ya publicado', 'informativo',
  CAST(COUNTIF(es_tardio) AS STRING), 'OK', 'INFORMATIVO', 'Marcar el período como revisado en el tablero'
FROM (SELECT es_tardio FROM {curated}.fact_ventas WHERE corte_id = '{corte}' AND seq_origen = {seq}
      UNION ALL
      SELECT es_tardio FROM {curated}.fact_devoluciones WHERE corte_id = '{corte}' AND seq_origen = {seq})
