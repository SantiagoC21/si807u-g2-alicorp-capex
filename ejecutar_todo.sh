#!/usr/bin/env bash
# Ejecuta todas las pruebas en BigQuery: Anexo E (P1-P4, P8), caso propio (P1-P4, P6, P8), prueba (P5) y FinOps (P7).
# Uso: bash ejecutar_todo.sh <ID_DEL_PROYECTO> [sufijo] [--pausa-p8]
#   sufijo: etiqueta para una nueva ejecución sin borrar la anterior (por ejemplo r2).
#   --pausa-p8: se detiene durante la interrupción de P8 para capturar Power BI.
set -uo pipefail
PROYECTO="${1:?Indica el ID del proyecto}"; SUFIJO="${2:-}"; PAUSA="${3:-}"
cd "$(dirname "$0")"
source .venv/bin/activate 2>/dev/null || true
EXTRA=(); [ -n "$SUFIJO" ] && EXTRA+=(--sufijo "$SUFIJO"); [ "$PAUSA" = "--pausa-p8" ] && EXTRA+=(--pausa-p8)
LOG="evidencias/bigquery/ejecucion_$(date -u +%Y%m%dT%H%M%SZ).log"; mkdir -p evidencias/bigquery
for ESP in anexoe propio prueba; do
  echo "===== Escenario $ESP =====" | tee -a "$LOG"
  python3 orquestador/pc3.py --proyecto "$PROYECTO" "${EXTRA[@]}" escenario --espacio "$ESP" 2>&1 | tee -a "$LOG"
done
echo "===== FinOps P7 (consultas equivalentes) =====" | tee -a "$LOG"
python3 orquestador/pc3.py --proyecto "$PROYECTO" "${EXTRA[@]}" finops --espacio propio 2>&1 | tee -a "$LOG"
echo "Bitácora completa en $LOG y en evidencias/bigquery/"
