#!/usr/bin/env bash
# Prepara Cloud Shell para ejecutar el paquete. Uso: bash setup_cloudshell.sh <ID_DEL_PROYECTO>
set -euo pipefail
PROYECTO="${1:?Indica el ID del proyecto de Google Cloud}"
cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt
gcloud config set project "$PROYECTO" >/dev/null
echo "Proyecto activo: $(gcloud config get-value project 2>/dev/null)"
python3 -c "from google.cloud import bigquery; c=bigquery.Client(project='$PROYECTO'); print('Conexión a BigQuery OK. Datasets existentes:', [d.dataset_id for d in c.list_datasets()])"
echo "Listo. En cada sesión nueva ejecuta: source .venv/bin/activate"
