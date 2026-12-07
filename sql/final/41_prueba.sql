CREATE TEMP TABLE v1 AS
SELECT oi, corte_id, h, objetivo, h AS h_copia,
       CAST(mes_del_anio AS STRING) AS mes_cat, neto_l0, neto_l1, neto_l2, neto_m3, neto_m6, neto_m12, neto_sd12,
       ratio_pb_3m, subejec_l0, subejec_3m, aj_6m, tard_6m, pb_objetivo, neto_l12, frente, sociedad, moneda, grupo_clasificacion
FROM `ine-alicorp.g2_final_ml.ds_m1` WHERE particion = 'prueba';

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_ml.pred_m1_prueba` AS
WITH q AS (
  SELECT moneda, APPROX_QUANTILES(neto_m12, 4)[OFFSET(3)] AS p75
  FROM `ine-alicorp.g2_final_ml.ds_m1` WHERE particion = 'entrenamiento' GROUP BY moneda),
l AS (SELECT oi, corte_id, h, predicted_objetivo AS pred_lin FROM ML.PREDICT(MODEL `ine-alicorp.g2_final_ml.m1_lin_v1`, TABLE v1)),
b AS (SELECT oi, corte_id, h, predicted_objetivo AS pred_bt FROM ML.PREDICT(MODEL `ine-alicorp.g2_final_ml.m1_bt_v1`, TABLE v1))
SELECT v1.oi, v1.corte_id, v1.h, v1.moneda, v1.frente, CAST(v1.objetivo AS FLOAT64) AS objetivo,
       l.pred_lin, b.pred_bt, CAST(v1.neto_l0 AS FLOAT64) AS pred_pers, CAST(v1.neto_l12 AS FLOAT64) AS pred_est,
       v1.neto_m12 >= q.p75 AS es_grande
FROM v1
JOIN l ON l.oi = v1.oi AND l.corte_id = v1.corte_id AND l.h = v1.h
JOIN b ON b.oi = v1.oi AND b.corte_id = v1.corte_id AND b.h = v1.h
JOIN q ON q.moneda = v1.moneda;

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_ml.eval_m1_prueba` AS
WITH u AS (
  SELECT h, moneda, es_grande, objetivo, x.modelo, x.pred
  FROM `ine-alicorp.g2_final_ml.pred_m1_prueba`,
  UNNEST([STRUCT('m1_lin_v1' AS modelo, pred_lin AS pred), ('m1_bt_v1', pred_bt), ('persistencia', pred_pers), ('estacional', pred_est)]) AS x)
SELECT modelo, h, moneda, 'todos' AS segmento, COUNT(*) AS n,
       ROUND(AVG(ABS(objetivo - pred)), 2) AS mae, ROUND(SQRT(AVG(POW(objetivo - pred, 2))), 2) AS rmse
FROM u GROUP BY modelo, h, moneda
UNION ALL
SELECT modelo, h, moneda, 'grandes', COUNT(*),
       ROUND(AVG(ABS(objetivo - pred)), 2), ROUND(SQRT(AVG(POW(objetivo - pred, 2))), 2)
FROM u WHERE es_grande GROUP BY modelo, h, moneda;

CREATE TEMP TABLE v2 AS
SELECT oi, corte_id, etiqueta,
       CAST(mes_del_anio AS STRING) AS mes_cat, neto_l0, neto_l1, neto_l2, neto_m3, neto_m6, neto_m12, neto_sd12,
       ratio_pb_3m, subejec_l0, subejec_3m, aj_6m, tard_6m, pb_objetivo, neto_l12, frente, sociedad, moneda, grupo_clasificacion
FROM `ine-alicorp.g2_final_ml.ds_m2` WHERE particion = 'prueba';

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_ml.pred_m2_prueba` AS
WITH q AS (
  SELECT moneda, APPROX_QUANTILES(neto_m12, 4)[OFFSET(3)] AS p75
  FROM `ine-alicorp.g2_final_ml.ds_m2` WHERE particion = 'entrenamiento' GROUP BY moneda),
l AS (SELECT oi, corte_id, (SELECT prob FROM UNNEST(predicted_etiqueta_probs) WHERE label = 1) AS p_log
      FROM ML.PREDICT(MODEL `ine-alicorp.g2_final_ml.m2_log_v1`, TABLE v2)),
b AS (SELECT oi, corte_id, (SELECT prob FROM UNNEST(predicted_etiqueta_probs) WHERE label = 1) AS p_bt
      FROM ML.PREDICT(MODEL `ine-alicorp.g2_final_ml.m2_bt_v1`, TABLE v2))
SELECT v2.oi, v2.corte_id, v2.moneda, v2.frente, v2.etiqueta, v2.subejec_l0, l.p_log, b.p_bt,
       v2.neto_m12 >= q.p75 AS es_grande
FROM v2
JOIN l ON l.oi = v2.oi AND l.corte_id = v2.corte_id
JOIN b ON b.oi = v2.oi AND b.corte_id = v2.corte_id
JOIN q ON q.moneda = v2.moneda;

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_ml.eval_m2_prueba_umbral` AS
WITH u AS (
  SELECT etiqueta, x.modelo, x.p
  FROM `ine-alicorp.g2_final_ml.pred_m2_prueba`,
  UNNEST([STRUCT('m2_log_v1' AS modelo, p_log AS p), ('m2_bt_v1', p_bt)]) AS x),
t AS (SELECT ROUND(x, 2) AS umbral FROM UNNEST(GENERATE_ARRAY(0.20, 0.80, 0.05)) AS x)
SELECT modelo, umbral, COUNT(*) AS n,
       COUNTIF(p >= umbral AND etiqueta = 1) AS tp, COUNTIF(p >= umbral AND etiqueta = 0) AS fp,
       COUNTIF(p < umbral AND etiqueta = 1) AS fn, COUNTIF(p < umbral AND etiqueta = 0) AS tn,
       ROUND(SAFE_DIVIDE(COUNTIF(p >= umbral AND etiqueta = 1), COUNTIF(p >= umbral)), 3) AS precision_,
       ROUND(SAFE_DIVIDE(COUNTIF(p >= umbral AND etiqueta = 1), COUNTIF(etiqueta = 1)), 3) AS recall
FROM u CROSS JOIN t GROUP BY modelo, umbral
UNION ALL
SELECT 'regla_subejec_l0', NULL, COUNT(*),
       COUNTIF(subejec_l0 = 1 AND etiqueta = 1), COUNTIF(subejec_l0 = 1 AND etiqueta = 0),
       COUNTIF(IFNULL(subejec_l0, 0) = 0 AND etiqueta = 1), COUNTIF(IFNULL(subejec_l0, 0) = 0 AND etiqueta = 0),
       ROUND(SAFE_DIVIDE(COUNTIF(subejec_l0 = 1 AND etiqueta = 1), COUNTIF(subejec_l0 = 1)), 3),
       ROUND(SAFE_DIVIDE(COUNTIF(subejec_l0 = 1 AND etiqueta = 1), COUNTIF(etiqueta = 1)), 3)
FROM `ine-alicorp.g2_final_ml.pred_m2_prueba`;

CREATE OR REPLACE TABLE `ine-alicorp.g2_final_ml.eval_m2_prueba_auc` AS
SELECT 'm2_log_v1' AS modelo, roc_auc, log_loss FROM ML.EVALUATE(MODEL `ine-alicorp.g2_final_ml.m2_log_v1`, TABLE v2)
UNION ALL
SELECT 'm2_bt_v1', roc_auc, log_loss FROM ML.EVALUATE(MODEL `ine-alicorp.g2_final_ml.m2_bt_v1`, TABLE v2);
