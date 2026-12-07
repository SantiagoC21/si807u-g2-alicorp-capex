-- PC3 G2 · Caso propio · Controles sobre el corte candidato {corte} (intento seq {seq}).
SELECT 'UNICIDAD' AS control, 'Una fila por OI y mes en fact_ejecucion' AS regla, '0 duplicados' AS umbral,
  CAST(COUNT(*) - COUNT(DISTINCT CONCAT(oi, '|', CAST(mes AS STRING))) AS STRING) AS observado,
  IF(COUNT(*) = COUNT(DISTINCT CONCAT(oi, '|', CAST(mes AS STRING))), 'OK', 'FALLA') AS estado,
  'BLOQUEANTE' AS severidad, 'No publicar; revisar regla de versión' AS accion
FROM {curated}.fact_ejecucion WHERE corte_id = '{corte}'
UNION ALL
SELECT 'UNICIDAD', 'Una fila por evento en fact_ajuste', '0 duplicados',
  CAST(COUNT(*) - COUNT(DISTINCT evento_id) AS STRING),
  IF(COUNT(*) = COUNT(DISTINCT evento_id), 'OK', 'FALLA'), 'BLOQUEANTE', 'No publicar'
FROM {curated}.fact_ajuste WHERE corte_id = '{corte}'
UNION ALL
SELECT 'COMPLETITUD', 'Hechos con versión de OI asignada a su fecha de negocio (SCD)', '0 filas sin versión',
  CAST(COUNTIF(sk_oi IS NULL OR moneda IS NULL OR clasificacion_historica IS NULL) AS STRING),
  IF(COUNTIF(sk_oi IS NULL OR moneda IS NULL OR clasificacion_historica IS NULL) = 0, 'OK', 'FALLA'),
  'BLOQUEANTE', 'No publicar; revisar vigencias del catálogo'
FROM (SELECT sk_oi, moneda, clasificacion_historica FROM {curated}.fact_ejecucion WHERE corte_id = '{corte}'
      UNION ALL
      SELECT sk_oi, moneda, clasificacion_historica FROM {curated}.fact_ajuste WHERE corte_id = '{corte}')
UNION ALL
SELECT 'INTEGRIDAD', 'Ajustes con OI presente en dim_oi del mismo corte', '0 huérfanos',
  CAST(COUNTIF(d.oi IS NULL) AS STRING), IF(COUNTIF(d.oi IS NULL) = 0, 'OK', 'FALLA'), 'BLOQUEANTE', 'No publicar'
FROM {curated}.fact_ajuste a
LEFT JOIN (SELECT DISTINCT oi FROM {curated}.dim_oi WHERE corte_id = '{corte}') d ON d.oi = a.oi
WHERE a.corte_id = '{corte}'
UNION ALL
SELECT 'DOMINIO', 'Montos reales >= 0 e importes de ajuste > 0', '0 filas',
  CAST(COUNTIF(v < 0 OR (t = 'A' AND v = 0)) AS STRING),
  IF(COUNTIF(v < 0 OR (t = 'A' AND v = 0)) = 0, 'OK', 'FALLA'), 'BLOQUEANTE', 'No publicar'
FROM (SELECT 'R' AS t, monto_real AS v FROM {curated}.fact_ejecucion WHERE corte_id = '{corte}'
      UNION ALL SELECT 'A', importe FROM {curated}.fact_ajuste WHERE corte_id = '{corte}')
UNION ALL
SELECT 'DOMINIO', 'Vigencias de OI sin solapamiento', '0 solapes',
  CAST(COUNT(*) AS STRING), IF(COUNT(*) = 0, 'OK', 'FALLA'), 'BLOQUEANTE', 'No publicar; corregir catálogo'
FROM {curated}.dim_oi a
JOIN {curated}.dim_oi b
  ON a.corte_id = b.corte_id AND a.oi = b.oi AND a.vigente_desde < b.vigente_desde
 AND (a.vigente_hasta IS NULL OR a.vigente_hasta > b.vigente_desde)
WHERE a.corte_id = '{corte}'
UNION ALL
SELECT 'VIGENCIA', 'Cada hecho con exactamente una versión de OI aplicable en su fecha de negocio',
  '0 hechos', CAST(COUNTIF(n <> 1) AS STRING), IF(COUNTIF(n <> 1) = 0, 'OK', 'FALLA'),
  'BLOQUEANTE', 'No publicar; corregir vigencias del catálogo'
FROM (
  SELECT h.clave, COUNT(d.oi) AS n
  FROM (SELECT DISTINCT CONCAT('E|', oi, '|', CAST(mes AS STRING)) AS clave, oi, mes AS fecha
        FROM {curated}.fact_ejecucion WHERE corte_id = '{corte}'
        UNION ALL
        SELECT DISTINCT CONCAT('A|', evento_id), oi, fecha_evento
        FROM {curated}.fact_ajuste WHERE corte_id = '{corte}') h
  LEFT JOIN {curated}.dim_oi d
    ON d.corte_id = '{corte}' AND d.oi = h.oi AND h.fecha >= d.vigente_desde
   AND (d.vigente_hasta IS NULL OR h.fecha < d.vigente_hasta)
  GROUP BY h.clave)
UNION ALL
SELECT 'CONCILIACION', 'Monto real trusted = monto real candidato', 'diferencia 0,00',
  CAST(t.total - c.total AS STRING), IF(t.total = c.total, 'OK', 'FALLA'), 'BLOQUEANTE', 'No publicar'
FROM (SELECT COALESCE(SUM(monto), 0) AS total FROM {trusted}.f1_real) t,
     (SELECT COALESCE(SUM(monto_real), 0) AS total FROM {curated}.fact_ejecucion WHERE corte_id = '{corte}') c
UNION ALL
SELECT 'CONCILIACION', 'Importe de ajustes trusted = importe candidato', 'diferencia 0,00',
  CAST(t.total - c.total AS STRING), IF(t.total = c.total, 'OK', 'FALLA'), 'BLOQUEANTE', 'No publicar'
FROM (SELECT COALESCE(SUM(importe), 0) AS total FROM {trusted}.f2_ajustes) t,
     (SELECT COALESCE(SUM(importe), 0) AS total FROM {curated}.fact_ajuste WHERE corte_id = '{corte}') c
UNION ALL
SELECT 'CUARENTENA', 'Filas rechazadas del intento / filas recibidas', '<= 30 %',
  CAST(COUNTIF(motivo_rechazo IS NOT NULL) AS STRING) || ' de ' || CAST(COUNT(*) AS STRING),
  IF(COUNTIF(motivo_rechazo IS NOT NULL) <= 0.30 * COUNT(*), 'OK', 'FALLA'), 'BLOQUEANTE',
  'Si se supera, el archivo se considera defectuoso y no se publica'
FROM (SELECT motivo_rechazo FROM {trusted}.f1_real_validacion WHERE seq = {seq}
      UNION ALL SELECT motivo_rechazo FROM {trusted}.f2_ajustes_validacion WHERE seq = {seq}
      UNION ALL SELECT motivo_rechazo FROM {trusted}.f3_catalogo_validacion WHERE seq = {seq}
      UNION ALL SELECT motivo_rechazo FROM {trusted}.f4_pb_validacion WHERE seq = {seq})
UNION ALL
SELECT 'OPORTUNIDAD', 'Registros del intento con fecha de negocio en período ya publicado', 'informativo',
  CAST(COUNTIF(es_tardio) AS STRING), 'OK', 'INFORMATIVO', 'Marcar el período como revisado en el tablero'
FROM (SELECT es_tardio FROM {curated}.fact_ejecucion WHERE corte_id = '{corte}' AND seq_origen = {seq}
      UNION ALL
      SELECT es_tardio FROM {curated}.fact_ajuste WHERE corte_id = '{corte}' AND seq_origen = {seq})
