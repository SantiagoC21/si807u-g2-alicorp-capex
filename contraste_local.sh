#!/usr/bin/env bash
# Corre el mismo SQL en DuckDB (traducido con sqlglot). Sirve para depurar y como contraste; NO es evidencia en la nube.
set -euo pipefail
cd "$(dirname "$0")"
pip install --quiet -r requirements-local.txt
rm -f evidencias/duckdb/contraste_local.duckdb
for ESP in anexoe propio prueba; do python3 orquestador/pc3.py --motor duckdb escenario --espacio "$ESP"; done
python3 independiente/calc_anexo_e.py
