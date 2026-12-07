# SI807U · Grupo 2 · Portafolio CAPEX de Alicorp — Examen final integrador

Integra la solución de PC3 (historial versionado) y PC4 (publicación controlada y tablero) con dos modelos ejecutados en la nube:

- **M1 · Pronóstico:** neto ejecutado por OI a 1, 2 y 3 meses (regresión lineal, BigQuery ML).
- **M2 · Clasificación:** riesgo de subejecución del mes siguiente (neto maduro < 80 % del PB) con árboles potenciados (BigQuery ML).

Corte de inferencia: `H202605` (predice jun–ago 2026). Versión del conjunto de datos: `DS-G2-FINAL-v1`.

## 1. Servicios

| Servicio | Uso |
|---|---|
| BigQuery (sandbox, proyecto `ine-alicorp`, región US) | Almacenamiento, vistas, entrenamiento e inferencia con BigQuery ML |
| Cloud Shell | Ejecución de scripts SQL y del orquestador Python |
| Power BI Desktop / Service (workspace `PC4_G2_CAPEX`) | Tablero, RLS por sociedad, exportación PDF |
| GitHub | Versionado del código y la evidencia |

Restricciones del sandbox: sin DML (se usa `CREATE OR REPLACE TABLE ... AS SELECT`, cargas y consultas con destino `WRITE_APPEND`) y vencimiento de tablas a los 60 días.

## 2. Datasets

| Dataset | Contenido |
|---|---|
| `g2_propio_curated` | Herencia PC3: historial versionado real (C1–C3) |
| `g2_pc4val_curated`, `g2_pc4val_bi` | Herencia PC4: hechos publicados, puntero de corte y vistas KPI |
| `g2_final_hist` | Historial ampliado (generador sintético calibrado + datos reales C3), cortes y manifiesto |
| `g2_final_ml` | Conjuntos `ds_m1` / `ds_m2`, protocolo, modelos, evaluaciones, selección, `pred_salidas` y puntero `pred_publicada` |
| `g2_final_control` | Bitácora de corridas, jobs, alertas y conciliación F1 |
| `g2_final_prueba` | Entorno de prueba del orquestador (simulaciones) |
| `g2_final_bi` | Vistas autorizadas para el tablero |
| `g2_final_bi_aperu` | Vistas filtradas a Alicorp Perú (perfil restringido) |

No se tocan los datasets `g2_anexoe_*` (Anexo E de PC3, fuera del examen).

## 3. Permisos

| Perfil | Cuenta | Acceso |
|---|---|---|
| Propietario | dueño del proyecto `ine-alicorp` | Todo |
| Lector BI (autorizado) | pedro.castillo.s@uni.pe | READER en `g2_final_bi` y `g2_pc4val_bi` |
| Lector restringido | pedrosantiagocastillosilva@gmail.com | READER solo en `g2_final_bi_aperu` |

Ambos lectores tienen a nivel de proyecto los roles `roles/bigquery.jobUser` y `roles/serviceusage.serviceUsageConsumer`. No leen las tablas base: las vistas de `g2_final_bi` y `g2_final_bi_aperu` son vistas autorizadas en los datasets de origen. En Power BI, el rol RLS filtra con `CONTAINSSTRING([sociedad], "Alicorp Per")`.

## 4. Dependencias

```bash
gcloud config set project ine-alicorp
python3 -m venv .venv && source .venv/bin/activate
pip install google-cloud-bigquery==3.47.0
```

## 5. Parámetros principales

| Parámetro | Valor | Dónde |
|---|---|---|
| Semilla del generador | `G2-FINAL-2026` | `sql/final/10_generador.sql` |
| Calibración | `sigma_q=0.15`, `sigma_m=0.20`, `factor_pb=0.94` | `sql/final/10_generador.sql` |
| Días de madurez de la etiqueta | 45 | `sql/final/20_vista_historica.sql` |
| Partición temporal (mes objetivo) | entrenamiento 2024-01..2025-03 · validación 2025-04..2025-09 · prueba 2025-10..2026-05 | `sql/final/20_vista_historica.sql` |
| Corte de inferencia | `H202605` | `sql/final/20_vista_historica.sql`, `--corte` |
| Aceptación M1 | MAE ≤ 0.90 × mejor línea base (persistencia o estacional), por horizonte y moneda | `docs/final/protocolo.csv` |
| Criterio M2 | máximo recall con precisión ≥ 0.60; umbral elegido 0.20 | `docs/final/protocolo.csv` |
| Niveles de riesgo | ALTO ≥ 0.50 · MEDIO 0.20–0.50 · BAJO < 0.20 | `g2_final_ml.niveles_riesgo` |
| Monitoreo | deriva > 0.25 · frescura > 45 días · proporción ALTO fuera de [0.30, 0.65] | `orquestador/final_pipeline.py` |
| Validaciones de publicación | esquema (18 columnas), unicidad, cobertura M1/M2 ≥ 0.99, rango, corte vigente | `orquestador/final_pipeline.py` |

Opciones del orquestador `orquestador/final_pipeline.py`:

| Opción | Efecto |
|---|---|
| `--entorno prod\|prueba` | Datasets de salida y control |
| `--corte HAAAAMM` | Corte de entrada |
| `--preparar` | Ejecuta la preparación (`20_vista_historica.sql`) dentro de la misma corrida |
| `--forzar` | Re-ejecución completa aunque la huella ya esté publicada (`REEJECUCION_FORZADA`) |
| `--simular incompleta\|deriva` | Solo en `prueba`: entrada incompleta o con deriva |
| `--fecha-operacion` | Fecha simulada de operación |
| `--restaurar CORRIDA_ID` | Vuelve a publicar una corrida anterior validada |

## 6. Orden de ejecución

```bash
B="bq query --use_legacy_sql=false"
# 1. Historial ampliado y calibración
$B < sql/final/10_generador.sql
$B < sql/final/11_calibracion.sql
$B < sql/final/11b_calibracion_pb.sql
# 2. Vista histórica y conjuntos M1/M2 (también se puede ejecutar con --preparar)
$B < sql/final/20_vista_historica.sql
# 3. Protocolo: cargar docs/final/protocolo.csv en g2_final_ml.protocolo ANTES de abrir la prueba
# 4. Entrenamiento de candidatos
$B < sql/final/31_m1_lin.sql
$B < sql/final/32_m1_bt.sql
$B < sql/final/33_m2_log.sql
$B < sql/final/34_m2_bt.sql
# 5. Validación y selección (seleccion, niveles_riesgo y decision_uso desde docs/final/)
$B < sql/final/40_validacion.sql
# 6. Evaluación única en la prueba reservada
$B < sql/final/41_prueba.sql
# 7. Vistas del tablero y permisos
$B < sql/final/50_vistas_bi.sql
python orquestador/final_permisos.py
# 8. Corrida de producción: preparación, inferencia, monitoreo, validación y publicación
python orquestador/final_pipeline.py --entorno prod --corte H202605 --preparar
# 9. Conciliación de KPI heredados (F1)
python orquestador/final_conciliacion.py --tablero-k1 <valor> --tablero-k2 <valor>
# 10. Power BI: Actualizar y publicar en PC4_G2_CAPEX
```

Una corrida repetida con los mismos datos se clasifica `SIN_CAMBIOS` y no vuelve a publicar.

## 7. Evidencia

Todo está en `evidencias/final/`: conciliación F1, perfiles F6, salidas de las pruebas de operación, traza F9 (`F9_traza_corrida.txt`), modelos (`F9_modelos.txt`), reproducciones y PDF de F8. Las métricas de validación y prueba están en las tablas `eval_*` de `g2_final_ml` y en `docs/final/`.

## 8. Limpieza

```bash
for d in g2_final_hist g2_final_ml g2_final_control g2_final_prueba g2_final_bi g2_final_bi_aperu; do
  bq rm -r -f -d ine-alicorp:$d
done
```

Después quita los roles de proyecto y los accesos de los dos lectores, y elimina el informe y el modelo semántico de `PC4_G2_CAPEX`. En el sandbox las tablas vencen solas a los 60 días: las del examen alrededor del 22-01-2027 (C3) y del 29-01-2027 (PC4). Los datasets heredados de PC3/PC4 se conservan porque los usa la conciliación F1.
