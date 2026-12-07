"""Genera las matrices B1, B2, B3, B5 y B6 (Anexo B) y agrega a B7 las etapas de entrenamiento y tablero."""
import csv
from pathlib import Path

D = Path(__file__).parent
GH = "https://github.com/SantiagoC21/si807u-g2-alicorp-capex/blob/main/"
CORRIDA = "R20261207230010-1abbdb"


def escribir(nombre, cabecera, filas, modo="w"):
    with open(D / nombre, modo, newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if modo == "w":
            w.writerow(cabecera)
        w.writerows(filas)
    print(f"{nombre}: {len(filas)} filas")


escribir("B1_continuidad.csv",
  ["entregable", "version", "corte", "cambio_examen", "criterio", "resultado", "evidencia"], [
  ["PC3 · Historial versionado (g2_propio_curated)", "C1–C3", "C3",
   "Base real del historial ampliado; meses reales en la partición de prueba",
   "El estado de C3 no cambia", "estado_hash_c3 1faef3a5… registrado en el manifiesto", "g2_final_hist.manifiesto"],
  ["PC4 · KPI K1 (ejecución bruta) y K2 (ejecución neta)", "g2_pc4val_bi.v_kpi_historial", "C1_L1 y C2_L2",
   "Conciliación en tres fuentes: Python independiente, SQL y tablero",
   "Igualdad exacta en cada corte, mes y moneda", "12/12 CONCILIA; C2_L2 marzo PEN: K1 10 754,00 y K2 10 718,68",
   GH + "evidencias/final/F1_conciliacion.csv"],
  ["PC4 · Corrección histórica", "C1_L1 → C2_L2", "C2_L2",
   "Se reproduce el corte previo y el corregido",
   "La revisión cambia solo los meses afectados",
   "Marzo PEN: K1 10 744 → 10 754; K2 10 720,68 → 10 718,68; enero sin cambio; febrero reclasifica sin cambiar el total",
   GH + "evidencias/final/F1_conciliacion.csv"],
  ["PC4 · Publicación controlada (puntero condicional, BASE_OBSOLETA)", "C2_L2", "C2_L2",
   "Mismo patrón para pred_salidas / pred_publicada",
   "Las corridas de modelos no mueven los punteros descriptivos",
   "Punteros descriptivos siguen en C3 y C2_L2 tras todas las corridas", "g2_final_control.corridas"],
  ["PC4 · Perfiles de acceso", "Roles PC4", "C2_L2",
   "Se verifican los perfiles heredados",
   "El lector BI lee las vistas BI y no la capa curada",
   "g2_pc4val_bi: OK; g2_pc4val_curated: accessDenied", GH + "evidencias/final/F1_perfiles_heredados.csv"],
  ["PC4 · Tablero y RLS (PC4_G2_CAPEX)", "Informe PC4", "C2_L2",
   "Página de predicciones, RLS extendido y vistas filtradas en BigQuery (g2_final_bi_aperu)",
   "El perfil restringido solo ve Alicorp Perú", "Ver F6",
   GH + "evidencias/final/F6_restringido_totales.csv"],
])

escribir("B2_disponibilidad.csv",
  ["campo", "fuente", "unidad", "fecha_negocio", "fecha_disponible", "instante_prediccion", "corte", "regla_inclusion"], [
  ["neto_l0 … neto_m12, sd12 (versión 1)", "g2_final_hist.ejecucion_version", "moneda de la OI", "mes de ejecución",
   "publicación del corte (día 10 del mes siguiente); reales C3: último día del mes + 5", "fecha de publicación del corte",
   "HAAAAMM", "fecha_disponible <= instante"],
  ["Revisión versión 2", "g2_final_hist.ejecucion_version", "moneda de la OI", "mes de ejecución",
   "15–40 días después del cierre", "fecha de publicación del corte", "HAAAAMM",
   "Solo entra si llegó antes del instante; ej. OI00007 jun 2025: v1 933 en H202506, v2 1298 en H202507 (llegó 03-ago)"],
  ["aj_6m, tard_6m (ajustes)", "g2_final_hist.ajuste_evento", "moneda de la OI", "mes del ajuste",
   "fecha de registro del ajuste (15 % tardíos)", "fecha de publicación del corte", "HAAAAMM", "fecha_disponible <= instante"],
  ["pb_objetivo, ratio_pb_3m", "g2_final_hist.pb_mes", "moneda de la OI", "mes presupuestado",
   "15-dic del año anterior (aprobación del PB)", "fecha de publicación del corte", "HAAAAMM",
   "Se usa solo si ya estaba aprobado; ej. PB NULL desde H202411 con h = 2"],
  ["etiqueta M2 (subejecución)", "g2_final_hist.neto_maduro", "indicador 0/1", "mes objetivo",
   "cierre del mes + 45 días (madurez)", "no se usa como predictor", "HAAAAMM",
   "Neto maduro < 80 % del PB; sin madurez la fila queda fuera de evaluación"],
  ["particion", "g2_final_ml.ds_m1 / ds_m2", "texto", "mes objetivo", "—", "—", "—",
   "Entrenamiento 2024-01..2025-03; validación 2025-04..2025-09; prueba 2025-10..2026-05; inferencia H202605"],
])

escribir("B3_modelos.csv",
  ["modelo", "referencia", "ventana", "poblacion", "metrica", "umbral", "valor", "segmento", "n", "ejecucion", "decision"], [
  ["m1_lin_v1", "persistencia (neto_l0) y estacional (neto_l12)", "validación 2025-04..09", "OI × h 1–3", "MAE",
   "≤ 0,90 × mejor referencia", "12,322", "todas", "9 000", "31_m1_lin.sql / 40_validacion.sql", "Seleccionado M1"],
  ["m1_bt_v1", "m1_lin_v1", "validación 2025-04..09", "OI × h 1–3", "MAE", "—", "mayor que m1_lin_v1 (eval_m1_val.csv)",
   "todas", "9 000", "32_m1_bt.sql / 40_validacion.sql", "Descartado"],
  ["m1_lin_v1", "persistencia y estacional", "prueba 2025-10..2026-05", "OI × h 1–3", "MAE por h y moneda",
   "≤ 0,90 × mejor referencia", "acepta 12/12 celdas; razón 0,72–0,82", "h × moneda", "12 000", "41_prueba.sql",
   "EN_USO"],
  ["m1_lin_v1", "mejor referencia", "prueba, meses reales C3", "OI reales", "MAE", "≤ 0,90 × referencia",
   "PEN 9,99 vs 12,96; USD 12,52 vs 17,36", "datos reales", "—", "41_prueba.sql", "Confirma EN_USO"],
  ["m2_bt_v1 (umbral 0,20)", "regla subejec_l0", "validación 2025-04..09", "OI h = 1 con PB", "recall con precisión ≥ 0,60",
   "0,20", "recall 0,94; precisión 0,652; marca 75,8 %", "todas", "2 970", "34_m2_bt.sql / 40_validacion.sql",
   "Seleccionado M2"],
  ["m2_log_v1", "m2_bt_v1", "prueba 2025-10..2026-05", "OI h = 1 con PB", "AUC", "—", "0,830 vs 0,847", "todas",
   "3 960", "33_m2_log.sql / 41_prueba.sql", "Descartado"],
  ["m2_bt_v1", "regla subejec_l0 (recall 0,734)", "prueba 2025-10..2026-05", "OI h = 1 con PB", "recall / precisión",
   "0,20", "recall 0,928; precisión 0,621", "todas", "3 960", "41_prueba.sql", "EN_USO_CONDICIONADO"],
  ["m2_bt_v1", "piso de precisión 0,60", "prueba 2025-10..2026-05", "OI grandes (cuartil superior neto_m12)",
   "precisión", "0,20", "0,478", "OI grandes", "—", "41_prueba.sql", "EXPERIMENTAL en OI grandes"],
  ["m2_bt_v1 nivel ALTO", "—", "prueba 2025-10..2026-05", "OI h = 1 con PB", "precisión / recall", "0,50",
   "0,789 / 0,735 (grandes 0,678 / 0,558)", "nivel ALTO", "—", "41_prueba.sql", "Base de la priorización en el tablero"],
])

escribir("B5_aceptacion.csv",
  ["prueba", "entorno_recurso", "entradas", "esperado", "observado", "estado", "intento", "enlace"], [
  ["F1 · Continuidad", "prod · g2_pc4val_curated, g2_pc4val_bi, tablero PC4",
   "Cortes C1_L1 y C2_L2, ene–mar, PEN/USD; cifras del tablero", "K1 y K2 iguales en Python, SQL y tablero",
   "12/12 CONCILIA; perfiles heredados OK / accessDenied", "ACEPTADA",
   "2 (el primer intento falló por un error de parámetro en el script; se corrigió a @corte_p)",
   GH + "evidencias/final/F1_conciliacion.csv"],
  ["F2 · Integridad temporal", "prod · g2_final_hist, g2_final_ml.ds_m1/ds_m2",
   "Versiones, ajustes y PB con fecha de disponibilidad", "La revisión tardía no entra en el corte anterior; controles en 0",
   "OI00007: v1 933 en H202506, v2 1298 en H202507; PB NULL cuando no estaba aprobado; controles = 0", "ACEPTADA", "1",
   GH + "sql/final/20_vista_historica.sql"],
  ["F3 · Evaluación reproducible", "prod · g2_final_ml (eval_*_prueba)", "Partición de prueba 2025-10..2026-05",
   "M1 supera 0,90 × referencia; M2 supera la regla con precisión ≥ 0,60",
   "M1 12/12; M2 recall 0,928 vs 0,734, precisión 0,621; falla en OI grandes (0,478)", "ACEPTADA (M2 condicionado)", "1",
   GH + "sql/final/41_prueba.sql"],
  ["F4 · Inferencia y reenvío", "prod · g2_final_ml.pred_salidas / pred_publicada", "Corte H202605, misma operación dos veces",
   "Se publica una vez; el reenvío no duplica ni cambia el corte visible",
   "R20261207205911-80ff2d PUBLICADO; reenvío SIN_CAMBIOS", "ACEPTADA", "2 (envío + reenvío)",
   GH + "docs/final/matrices/B4_publicacion.csv"],
  ["F5 · Fallo y recuperación", "prueba · g2_final_prueba", "--simular incompleta (10 % de OI fuera); --restaurar",
   "Validación bloquea; se conserva el último estado válido; restauración posible",
   "Incompleta BLOQUEADO; reintento BLOQUEADO; puntero en la corrida A; restauración a A tras la deriva", "ACEPTADA",
   "1 fallo + 1 reintento + restauración", GH + "docs/final/matrices/B4_publicacion.csv"],
  ["F6 · Seguridad", "prod · g2_final_bi, g2_final_bi_aperu, RLS Power BI",
   "Perfil autorizado y perfil restringido", "El restringido solo ve Alicorp Perú, incluidos los totales",
   "R1: Alicorp Perú 357 filas, 15 059,8 (igual a A1); R3/R4 accessDenied", "ACEPTADA", "1",
   GH + "evidencias/final/F6_jobs_perfiles.csv"],
  ["F7 · Monitoreo", "prueba · g2_final_prueba.alertas", "--simular deriva (neto × 1,6)",
   "Deriva > 0,25 genera alerta con acción y responsable",
   "ALERTA deriva 0,77; responsable Analista de control CAPEX", "ACEPTADA", "1",
   GH + "docs/final/matrices/B4_publicacion.csv"],
  ["F8 · Uso decisional", "Power BI Service · PC4_G2_CAPEX", "Corte H202605; Alicorp Perú; selecciones A y B",
   "El usuario identifica el corte, filtra y decide con un KPI y una salida del modelo",
   "A: may 4 927,57 → jun 5 099,70 (M1); B: 50 OI ALTO en uso condicionado (M2)", "ACEPTADA", "1",
   GH + "evidencias/final/F8_A_reproduccion.txt"],
  ["F9 · Ejecución integral cloud", "prod · BigQuery + Power BI Service", "--preparar --forzar, corte H202605",
   "Un ID enlaza preparación, inferencia, validación y publicación",
   CORRIDA + ": preparación → huella → inferencia → monitoreo → validación → publicación", "ACEPTADA", "1",
   GH + "evidencias/final/F9_traza_corrida.txt"],
])

escribir("B6_decision.csv",
  ["usuario", "kpi", "salida_modelo", "corte", "filtros", "umbral_regla", "accion", "responsable", "limite_uso"], [
  ["Analista de control CAPEX (lector BI)", "Neto observado may 2026: 4 927,57",
   "M1 neto estimado jun 5 099,70; jul 4 994,64; ago 4 965,46", "H202605 / " + CORRIDA,
   "sociedad = Alicorp Perú; mes = todos", "Revisar si el estimado cae frente a lo observado",
   "Mantener la planificación del trimestre; revisar con el corte de junio", "Analista de control CAPEX",
   "M1 no anticipa meses en cero ni picos atípicos; el total suma PEN y USD"],
  ["Analista de control CAPEX (lector BI)", "OI en riesgo ALTO (tarjeta): 60",
   "M2: 50 OI ALTO en uso condicionado (probabilidad ≥ 0,50)", "H202605 / " + CORRIDA,
   "sociedad = Alicorp Perú; mes = jun 2026; nivel_riesgo = ALTO; estado_uso = EN_USO_CONDICIONADO",
   "Nivel ALTO ≥ 0,50 (precisión en prueba 0,789)", "Revisar las 50 OI con sus responsables antes del cierre de junio",
   "Dueño de cada OI", "Las 10 OI grandes no se priorizan con M2 (EXPERIMENTAL); hay empates en 0,9964"],
])

escribir("B7_trazabilidad.csv", None, [
  ["entrenamiento", "BigQuery ML", "g2_final_ml.m1_lin_v1, m1_bt_v1, m2_log_v1, m2_bt_v1", "propietario del proyecto",
   "ver evidencias/final/jobs_entrenamiento.txt", "DS-G2-FINAL-v1 (entrenamiento)", "modelos v1", "DONE",
   "evidencias/final/F9_modelos.txt"],
  ["tablero", "Power BI Service", "workspace PC4_G2_CAPEX · página Predicciones CAPEX", "propietario del informe",
   "actualización 2026-12-07", CORRIDA, "informe publicado", "Completado", "evidencias/final/F8_A_seleccion.pdf"],
], modo="a")
