DECLARE semilla STRING DEFAULT 'G2-FINAL-2026';
CREATE TEMP FUNCTION u(k STRING) AS ((MOD(ABS(FARM_FINGERPRINT(k)), 1000000) + 0.5) / 1000000);
CREATE TEMP FUNCTION z(k STRING) AS (SQRT(-2 * LN(u(CONCAT(k, '|a')))) * COS(2 * ACOS(-1) * u(CONCAT(k, '|b'))));
CREATE TEMP FUNCTION est(m INT64) AS ([0.88, 0.92, 1.00, 0.97, 0.96, 1.00, 1.00, 1.02, 1.04, 1.06, 1.10, 1.25][OFFSET(m - 1)]);

SELECT 'real_C3' AS fuente,
       ROUND(AVG(sd), 3) AS sd_log_intra_oi,
       ROUND(APPROX_QUANTILES(sd, 4)[OFFSET(2)], 3) AS mediana
FROM (SELECT oi, STDDEV(LN(monto_real + 1)) AS sd
      FROM `ine-alicorp.g2_propio_curated.fact_ejecucion`
      WHERE corte_id = 'C3' GROUP BY oi);

WITH s AS (
  SELECT sq, sm FROM UNNEST([STRUCT(0.35 AS sq, 0.45 AS sm), (0.25, 0.30), (0.20, 0.25), (0.15, 0.20), (0.10, 0.15)])),
b AS (
  SELECT p.oi, m AS mes, p.base_real * est(EXTRACT(MONTH FROM m)) * 0.97 AS esperado, pb.monto_pb AS pb,
         CONCAT(semilla, '|', p.oi, '|', FORMAT_DATE('%Y%m', m)) AS k,
         CONCAT(semilla, '|', p.oi, '|2025Q', CAST(EXTRACT(QUARTER FROM m) AS STRING)) AS kq
  FROM `ine-alicorp.g2_final_hist.perfil_oi` p
  CROSS JOIN UNNEST(GENERATE_DATE_ARRAY(DATE '2025-01-01', DATE '2025-12-01', INTERVAL 1 MONTH)) AS m
  JOIN `ine-alicorp.g2_final_hist.pb_mes` pb ON pb.oi = p.oi AND pb.mes = m)
SELECT sq, sm, ROUND(SQRT(sq*sq + sm*sm), 3) AS sd_total,
       ROUND(SAFE_DIVIDE(
         COUNTIF(pb > 0 AND esperado * EXP(sq * z(kq) - sq*sq/2) * EXP(sm * z(CONCAT(k, '|e')) - sm*sm/2) < 0.8 * pb),
         COUNTIF(pb > 0)), 3) AS tasa_subejec_2025
FROM b CROSS JOIN s
GROUP BY sq, sm ORDER BY sd_total DESC;
