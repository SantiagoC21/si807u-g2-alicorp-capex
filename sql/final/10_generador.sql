DECLARE semilla STRING DEFAULT 'G2-FINAL-2026';
DECLARE mes_ini DATE DEFAULT DATE '2023-01-01';
DECLARE mes_fin_sint DATE DEFAULT DATE '2025-12-01';
DECLARE sigma_q FLOAT64 DEFAULT 0.15;
DECLARE sigma_m FLOAT64 DEFAULT 0.20;
DECLARE factor_pb FLOAT64 DEFAULT 0.94;

CREATE TEMP FUNCTION u(k STRING) AS ((MOD(ABS(FARM_FINGERPRINT(k)), 1000000) + 0.5) / 1000000);
CREATE TEMP FUNCTION z(k STRING) AS (SQRT(-2 * LN(u(CONCAT(k, '|a')))) * COS(2 * ACOS(-1) * u(CONCAT(k, '|b'))));
CREATE TEMP FUNCTION est(m INT64) AS ([0.88, 0.92, 1.00, 0.97, 0.96, 1.00, 1.00, 1.02, 1.04, 1.06, 1.10, 1.25][OFFSET(m - 1)]);
CREATE TEMP FUNCTION fanio(y INT64) AS (CASE y WHEN 2023 THEN 0.86 WHEN 2024 THEN 0.92 WHEN 2025 THEN 0.97 ELSE 1.0 END);

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_hist.oi` AS
SELECT oi, nombre_proyecto, frente, clasificacion, grupo_clasificacion, sociedad, moneda, estado
FROM `ine-alicorp.g2_propio_curated.dim_oi`
WHERE corte_id = 'C3' AND es_actual
QUALIFY ROW_NUMBER() OVER (PARTITION BY oi ORDER BY vigente_desde DESC) = 1;

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_hist.perfil_oi` AS
WITH e AS (
  SELECT oi, AVG(monto_real) AS r FROM `ine-alicorp.g2_propio_curated.fact_ejecucion`
  WHERE corte_id = 'C3' GROUP BY oi),
p AS (
  SELECT oi, AVG(pb) AS pb FROM (
    SELECT oi, mes, SUM(monto_pb) AS pb FROM `ine-alicorp.g2_propio_curated.fact_pb`
    WHERE corte_id = 'C3' AND nro_mes BETWEEN 1 AND 12 GROUP BY oi, mes)
  GROUP BY oi)
SELECT o.oi, o.moneda,
       GREATEST(IFNULL(e.r, 0), 1) / 0.946 AS base_real,
       IFNULL(p.pb, 0) / 0.946 AS base_pb
FROM `ine-alicorp.g2_final_hist.oi` o
LEFT JOIN e USING (oi) LEFT JOIN p USING (oi);

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_hist.ejecucion_version` AS
WITH m AS (SELECT mes FROM UNNEST(GENERATE_DATE_ARRAY(mes_ini, mes_fin_sint, INTERVAL 1 MONTH)) AS mes),
b AS (
  SELECT p.oi, p.moneda, m.mes,
         CONCAT(semilla, '|', p.oi, '|', FORMAT_DATE('%Y%m', m.mes)) AS k,
         CONCAT(semilla, '|', p.oi, '|', CAST(EXTRACT(YEAR FROM m.mes) AS STRING), 'Q', CAST(EXTRACT(QUARTER FROM m.mes) AS STRING)) AS kq,
         p.base_real * est(EXTRACT(MONTH FROM m.mes)) * fanio(EXTRACT(YEAR FROM m.mes)) AS esperado
  FROM `ine-alicorp.g2_final_hist.perfil_oi` p CROSS JOIN m),
v1 AS (
  SELECT oi, moneda, mes, k,
         IF(u(CONCAT(k, '|cero')) < 0.02, 0,
            ROUND(esperado * EXP(sigma_q * z(kq) - sigma_q * sigma_q / 2) * EXP(sigma_m * z(CONCAT(k, '|e')) - sigma_m * sigma_m / 2), 0)) AS monto
  FROM b)
SELECT oi, moneda, mes, 1 AS version, CAST(monto AS NUMERIC) AS monto_real,
       DATE_ADD(LAST_DAY(mes), INTERVAL 1 + CAST(FLOOR(u(CONCAT(k, '|d1')) * 7) AS INT64) DAY) AS fecha_disponible,
       'SINTETICO' AS origen
FROM v1
UNION ALL
SELECT oi, moneda, mes, 2, CAST(GREATEST(0, ROUND(monto * (1 + 0.15 * z(CONCAT(k, '|rv'))), 0)) AS NUMERIC),
       DATE_ADD(LAST_DAY(mes), INTERVAL 15 + CAST(FLOOR(u(CONCAT(k, '|d2')) * 26) AS INT64) DAY),
       'SINTETICO'
FROM v1 WHERE u(CONCAT(k, '|rev')) < 0.06
UNION ALL
SELECT oi, moneda, mes, 1, monto_real, DATE_ADD(LAST_DAY(mes), INTERVAL 5 DAY), 'C3'
FROM `ine-alicorp.g2_propio_curated.fact_ejecucion` WHERE corte_id = 'C3';

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_hist.pb_mes` AS
WITH m AS (SELECT mes FROM UNNEST(GENERATE_DATE_ARRAY(mes_ini, mes_fin_sint, INTERVAL 1 MONTH)) AS mes)
SELECT p.oi, p.moneda, m.mes,
       CAST(ROUND(p.base_pb * est(EXTRACT(MONTH FROM m.mes)) * fanio(EXTRACT(YEAR FROM m.mes))
            * EXP(0.08 * z(CONCAT(semilla, '|', p.oi, '|', CAST(EXTRACT(YEAR FROM m.mes) AS STRING), '|pb')) - 0.0032) * factor_pb, 0) AS NUMERIC) AS monto_pb,
       DATE(EXTRACT(YEAR FROM m.mes) - 1, 12, 15) AS fecha_disponible,
       'SINTETICO' AS origen
FROM `ine-alicorp.g2_final_hist.perfil_oi` p CROSS JOIN m
UNION ALL
SELECT oi, moneda, mes, SUM(monto_pb), DATE '2025-12-15', 'C3'
FROM `ine-alicorp.g2_propio_curated.fact_pb`
WHERE corte_id = 'C3' AND nro_mes BETWEEN 1 AND 12
GROUP BY oi, moneda, mes;

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_hist.ajuste_evento` AS
WITH m AS (SELECT mes FROM UNNEST(GENERATE_DATE_ARRAY(mes_ini, mes_fin_sint, INTERVAL 1 MONTH)) AS mes),
b AS (
  SELECT p.oi, p.moneda, m.mes, CONCAT(semilla, '|', p.oi, '|', FORMAT_DATE('%Y%m', m.mes), '|aj') AS k
  FROM `ine-alicorp.g2_final_hist.perfil_oi` p CROSS JOIN m),
s AS (
  SELECT oi, moneda, mes, k, u(CONCAT(k, '|tp')) AS utp, u(CONCAT(k, '|tar')) < 0.15 AS es_tardio
  FROM b WHERE u(k) < 0.04)
SELECT CONCAT('SJ-', oi, '-', FORMAT_DATE('%Y%m', mes)) AS evento_id, oi, moneda, mes,
       DATE_ADD(mes, INTERVAL CAST(FLOOR(u(CONCAT(k, '|fe')) * 28) AS INT64) DAY) AS fecha_evento,
       CASE WHEN utp < 0.69 THEN 'REVERSION_VALORIZACION' WHEN utp < 0.95 THEN 'RECLASIFICACION_A_GASTO' ELSE 'ANULACION_OC' END AS tipo_ajuste,
       CAST(ROUND(IF(moneda = 'PEN', 6, 13) * EXP(0.5 * z(CONCAT(k, '|ai')) - 0.125), 2) AS NUMERIC) AS importe,
       es_tardio,
       IF(es_tardio,
          DATE_ADD(LAST_DAY(mes), INTERVAL 12 + CAST(FLOOR(u(CONCAT(k, '|dt')) * 34) AS INT64) DAY),
          DATE_ADD(LAST_DAY(mes), INTERVAL 1 + CAST(FLOOR(u(CONCAT(k, '|dn')) * 8) AS INT64) DAY)) AS fecha_disponible,
       'SINTETICO' AS origen
FROM s
UNION ALL
SELECT evento_id, oi, moneda, mes, fecha_evento, tipo_ajuste, importe, es_tardio,
       IF(es_tardio, DATE_ADD(LAST_DAY(mes), INTERVAL 25 DAY), DATE_ADD(LAST_DAY(mes), INTERVAL 5 DAY)),
       'C3'
FROM `ine-alicorp.g2_propio_curated.fact_ajuste` WHERE corte_id = 'C3';

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_hist.cortes` AS
SELECT CONCAT('H', FORMAT_DATE('%Y%m', mes)) AS corte_id, mes AS mes_cierre,
       DATE_ADD(LAST_DAY(mes), INTERVAL 10 DAY) AS fecha_publicacion,
       IF(mes >= DATE '2026-01-01', 'C3', 'SINTETICO') AS origen
FROM UNNEST(GENERATE_DATE_ARRAY(mes_ini, DATE '2026-05-01', INTERVAL 1 MONTH)) AS mes;

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_hist.manifiesto` AS
SELECT semilla, sigma_q, sigma_m, factor_pb, CURRENT_TIMESTAMP() AS generado_en,
       (SELECT estado_hash FROM `ine-alicorp.g2_propio_curated.corte_publicado`) AS estado_hash_c3,
       t.tabla, t.filas, t.huella
FROM (
  SELECT 'oi' AS tabla, COUNT(*) AS filas, TO_HEX(MD5(STRING_AGG(TO_JSON_STRING(x), '' ORDER BY TO_JSON_STRING(x)))) AS huella FROM `ine-alicorp.g2_final_hist.oi` x
  UNION ALL SELECT 'perfil_oi', COUNT(*), TO_HEX(MD5(STRING_AGG(TO_JSON_STRING(x), '' ORDER BY TO_JSON_STRING(x)))) FROM `ine-alicorp.g2_final_hist.perfil_oi` x
  UNION ALL SELECT 'ejecucion_version', COUNT(*), TO_HEX(MD5(STRING_AGG(TO_JSON_STRING(x), '' ORDER BY TO_JSON_STRING(x)))) FROM `ine-alicorp.g2_final_hist.ejecucion_version` x
  UNION ALL SELECT 'pb_mes', COUNT(*), TO_HEX(MD5(STRING_AGG(TO_JSON_STRING(x), '' ORDER BY TO_JSON_STRING(x)))) FROM `ine-alicorp.g2_final_hist.pb_mes` x
  UNION ALL SELECT 'ajuste_evento', COUNT(*), TO_HEX(MD5(STRING_AGG(TO_JSON_STRING(x), '' ORDER BY TO_JSON_STRING(x)))) FROM `ine-alicorp.g2_final_hist.ajuste_evento` x
  UNION ALL SELECT 'cortes', COUNT(*), TO_HEX(MD5(STRING_AGG(TO_JSON_STRING(x), '' ORDER BY TO_JSON_STRING(x)))) FROM `ine-alicorp.g2_final_hist.cortes` x
) t;
