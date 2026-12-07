DECLARE dataset_version STRING DEFAULT 'DS-G2-FINAL-v1';
DECLARE dias_madurez INT64 DEFAULT 45;
DECLARE corte_inferencia STRING DEFAULT 'H202605';

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_hist.neto_conocido` AS
WITH c AS (
  SELECT corte_id, mes_cierre, fecha_publicacion AS instante FROM `ine-alicorp.g2_final_hist.cortes`),
e AS (
  SELECT c.corte_id, c.instante, c.mes_cierre, v.oi, v.mes,
         ARRAY_AGG(STRUCT(v.version AS version, v.monto_real AS monto_real) ORDER BY v.version DESC LIMIT 1)[OFFSET(0)] AS ult
  FROM c JOIN `ine-alicorp.g2_final_hist.ejecucion_version` v
    ON v.mes <= c.mes_cierre AND v.fecha_disponible <= c.instante
  GROUP BY c.corte_id, c.instante, c.mes_cierre, v.oi, v.mes),
a AS (
  SELECT c.corte_id, j.oi, j.mes, SUM(j.importe) AS aj, COUNT(*) AS n_aj, COUNTIF(j.es_tardio) AS n_tard
  FROM c JOIN `ine-alicorp.g2_final_hist.ajuste_evento` j
    ON j.mes <= c.mes_cierre AND j.fecha_disponible <= c.instante
  GROUP BY c.corte_id, j.oi, j.mes)
SELECT e.corte_id, e.instante, e.mes_cierre, e.oi, e.mes,
       e.ult.version AS version_conocida, e.ult.monto_real AS real_conocido,
       IFNULL(a.aj, 0) AS aj_conocido, e.ult.monto_real - IFNULL(a.aj, 0) AS neto_conocido,
       IFNULL(a.n_aj, 0) AS n_aj, IFNULL(a.n_tard, 0) AS n_tard
FROM e LEFT JOIN a ON a.corte_id = e.corte_id AND a.oi = e.oi AND a.mes = e.mes;

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_hist.neto_maduro` AS
WITH e AS (
  SELECT oi, mes, ARRAY_AGG(monto_real ORDER BY version DESC LIMIT 1)[OFFSET(0)] AS real, MAX(fecha_disponible) AS f_e
  FROM `ine-alicorp.g2_final_hist.ejecucion_version` GROUP BY oi, mes),
a AS (
  SELECT oi, mes, SUM(importe) AS aj, MAX(fecha_disponible) AS f_a
  FROM `ine-alicorp.g2_final_hist.ajuste_evento` GROUP BY oi, mes)
SELECT e.oi, e.mes, e.real - IFNULL(a.aj, 0) AS neto_maduro, p.monto_pb AS pb,
       DATE_ADD(LAST_DAY(e.mes), INTERVAL dias_madurez DAY) AS fecha_madurez,
       GREATEST(e.f_e, IFNULL(a.f_a, e.f_e)) AS ultima_llegada,
       IF(p.monto_pb > 0, (e.real - IFNULL(a.aj, 0)) < 0.8 * p.monto_pb, NULL) AS subejec
FROM e
LEFT JOIN a ON a.oi = e.oi AND a.mes = e.mes
LEFT JOIN `ine-alicorp.g2_final_hist.pb_mes` p ON p.oi = e.oi AND p.mes = e.mes;

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_ml.ds_base` AS
WITH k AS (
  SELECT n.*, p.monto_pb
  FROM `ine-alicorp.g2_final_hist.neto_conocido` n
  LEFT JOIN `ine-alicorp.g2_final_hist.pb_mes` p
    ON p.oi = n.oi AND p.mes = n.mes AND p.fecha_disponible <= n.instante)
SELECT k.corte_id, k.instante, k.mes_cierre, k.oi,
       o.frente, o.sociedad, o.moneda, o.grupo_clasificacion,
       MAX(IF(k.mes = k.mes_cierre, k.neto_conocido, NULL)) AS neto_l0,
       MAX(IF(k.mes = DATE_SUB(k.mes_cierre, INTERVAL 1 MONTH), k.neto_conocido, NULL)) AS neto_l1,
       MAX(IF(k.mes = DATE_SUB(k.mes_cierre, INTERVAL 2 MONTH), k.neto_conocido, NULL)) AS neto_l2,
       AVG(IF(k.mes > DATE_SUB(k.mes_cierre, INTERVAL 3 MONTH), k.neto_conocido, NULL)) AS neto_m3,
       AVG(IF(k.mes > DATE_SUB(k.mes_cierre, INTERVAL 6 MONTH), k.neto_conocido, NULL)) AS neto_m6,
       AVG(IF(k.mes > DATE_SUB(k.mes_cierre, INTERVAL 12 MONTH), k.neto_conocido, NULL)) AS neto_m12,
       STDDEV(IF(k.mes > DATE_SUB(k.mes_cierre, INTERVAL 12 MONTH), k.neto_conocido, NULL)) AS neto_sd12,
       SAFE_DIVIDE(SUM(IF(k.mes > DATE_SUB(k.mes_cierre, INTERVAL 3 MONTH), k.neto_conocido, 0)),
                   SUM(IF(k.mes > DATE_SUB(k.mes_cierre, INTERVAL 3 MONTH), k.monto_pb, 0))) AS ratio_pb_3m,
       MAX(IF(k.mes = k.mes_cierre AND k.monto_pb > 0, IF(k.neto_conocido < 0.8 * k.monto_pb, 1, 0), NULL)) AS subejec_l0,
       SUM(IF(k.mes > DATE_SUB(k.mes_cierre, INTERVAL 3 MONTH) AND k.monto_pb > 0 AND k.neto_conocido < 0.8 * k.monto_pb, 1, 0)) AS subejec_3m,
       SUM(IF(k.mes > DATE_SUB(k.mes_cierre, INTERVAL 6 MONTH), k.n_aj, 0)) AS aj_6m,
       SUM(IF(k.mes > DATE_SUB(k.mes_cierre, INTERVAL 6 MONTH), k.n_tard, 0)) AS tard_6m,
       COUNTIF(k.mes > DATE_SUB(k.mes_cierre, INTERVAL 12 MONTH)) AS meses_hist
FROM k JOIN `ine-alicorp.g2_final_hist.oi` o ON o.oi = k.oi
WHERE k.mes_cierre >= DATE '2023-12-01'
GROUP BY k.corte_id, k.instante, k.mes_cierre, k.oi, o.frente, o.sociedad, o.moneda, o.grupo_clasificacion;

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_ml.ds_m1` AS
WITH x AS (
  SELECT b.*, h, DATE_ADD(b.mes_cierre, INTERVAL h MONTH) AS mes_objetivo
  FROM `ine-alicorp.g2_final_ml.ds_base` b CROSS JOIN UNNEST([1, 2, 3]) AS h)
SELECT dataset_version AS dataset_id, x.*,
       EXTRACT(MONTH FROM x.mes_objetivo) AS mes_del_anio,
       p.monto_pb AS pb_objetivo,
       l.neto_conocido AS neto_l12,
       m.neto_maduro AS objetivo, m.fecha_madurez,
       CASE
         WHEN x.corte_id = corte_inferencia THEN 'inferencia'
         WHEN m.neto_maduro IS NULL THEN 'excluida'
         WHEN x.mes_objetivo BETWEEN DATE '2024-01-01' AND DATE '2025-03-01' THEN 'entrenamiento'
         WHEN x.mes_objetivo BETWEEN DATE '2025-04-01' AND DATE '2025-09-01' THEN 'validacion'
         WHEN x.mes_objetivo BETWEEN DATE '2025-10-01' AND DATE '2026-05-01' THEN 'prueba'
         ELSE 'excluida' END AS particion
FROM x
LEFT JOIN `ine-alicorp.g2_final_hist.pb_mes` p
  ON p.oi = x.oi AND p.mes = x.mes_objetivo AND p.fecha_disponible <= x.instante
LEFT JOIN `ine-alicorp.g2_final_hist.neto_conocido` l
  ON l.corte_id = x.corte_id AND l.oi = x.oi AND l.mes = DATE_SUB(x.mes_objetivo, INTERVAL 12 MONTH)
LEFT JOIN `ine-alicorp.g2_final_hist.neto_maduro` m
  ON m.oi = x.oi AND m.mes = x.mes_objetivo;

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_ml.ds_m2` AS
SELECT d.* EXCEPT (objetivo, h),
       CASE WHEN m.subejec IS NULL THEN NULL WHEN m.subejec THEN 1 ELSE 0 END AS etiqueta
FROM `ine-alicorp.g2_final_ml.ds_m1` d
LEFT JOIN `ine-alicorp.g2_final_hist.neto_maduro` m ON m.oi = d.oi AND m.mes = d.mes_objetivo
WHERE d.h = 1 AND d.pb_objetivo > 0;

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_ml.ds_manifiesto` AS
SELECT dataset_version AS dataset_id, CURRENT_TIMESTAMP() AS generado_en, dias_madurez, corte_inferencia,
       (SELECT STRING_AGG(CONCAT(tabla, ':', huella), ',' ORDER BY tabla) FROM `ine-alicorp.g2_final_hist.manifiesto`) AS huellas_fuente,
       t.*
FROM (
  SELECT 'ds_m1' AS tabla, particion, COUNT(*) AS filas, COUNT(DISTINCT oi) AS oi,
         MIN(mes_objetivo) AS desde, MAX(mes_objetivo) AS hasta,
         COUNTIF(neto_l12 IS NULL) AS nulos_l12, COUNTIF(pb_objetivo IS NULL) AS nulos_pb_obj,
         ROUND(AVG(objetivo), 2) AS media_objetivo, CAST(NULL AS FLOAT64) AS tasa_positiva,
         TO_HEX(MD5(STRING_AGG(TO_JSON_STRING(d), '' ORDER BY TO_JSON_STRING(d)))) AS huella
  FROM `ine-alicorp.g2_final_ml.ds_m1` d GROUP BY particion
  UNION ALL
  SELECT 'ds_m2', particion, COUNT(*), COUNT(DISTINCT oi), MIN(mes_objetivo), MAX(mes_objetivo),
         COUNTIF(neto_l12 IS NULL), COUNTIF(pb_objetivo IS NULL), NULL, ROUND(AVG(etiqueta), 3),
         TO_HEX(MD5(STRING_AGG(TO_JSON_STRING(d), '' ORDER BY TO_JSON_STRING(d))))
  FROM `ine-alicorp.g2_final_ml.ds_m2` d GROUP BY particion
) t;
