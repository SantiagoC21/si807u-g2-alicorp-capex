CREATE OR REPLACE MODEL `ine-alicorp.g2_final_ml.m1_bt_v1`
OPTIONS(model_type='BOOSTED_TREE_REGRESSOR', input_label_cols=['objetivo'], data_split_method='NO_SPLIT', early_stop=FALSE,
        max_iterations=50, learn_rate=0.1, max_tree_depth=6, subsample=1.0, enable_global_explain=TRUE) AS
SELECT h, CAST(mes_del_anio AS STRING) AS mes_cat, neto_l0, neto_l1, neto_l2, neto_m3, neto_m6, neto_m12, neto_sd12, ratio_pb_3m, subejec_l0, subejec_3m, aj_6m, tard_6m, pb_objetivo, neto_l12, frente, sociedad, moneda, grupo_clasificacion, objetivo FROM `ine-alicorp.g2_final_ml.ds_m1` WHERE particion = 'entrenamiento'
