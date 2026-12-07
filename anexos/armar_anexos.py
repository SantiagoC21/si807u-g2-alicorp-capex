"""Arma los Anexos C y E con la evidencia de BigQuery (evidencias/bigquery/...). Uso: python3 anexos/armar_anexos.py [sufijo]"""
import csv
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SUF = f"_{sys.argv[1]}" if len(sys.argv) > 1 else ""
EV = RAIZ / "evidencias" / "bigquery"


def leer(ruta):
    return list(csv.DictReader(open(ruta, encoding="utf-8"))) if ruta.exists() else []


filas = []
for esp in ("propio", "anexoe", "prueba"):
    d = EV / f"{esp}{SUF}"
    for p in leer(d / "pruebas.csv"):
        filas.append([f"{p['prueba']} ({esp})", p["intento_id"], p["corte_publicado"], p["entradas"], p["esperado"],
                      p["observado"], p["estado"], f"{p['evidencia']}; consulta: {p['consulta']}"])
    for c in leer(d / "controles.csv"):
        filas.append([f"{c['control']} ({esp})", c["intento_id"], c["corte_id"], c["regla"], c["umbral"], c["observado"],
                      c["estado"] + f" · {c['severidad']}", f"control.resultado_control; acción: {c['accion']}"])
with open(RAIZ / "anexos" / f"Anexo_C_pruebas_calidad_bigquery{SUF}.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["ID", "lote e intento", "corte", "regla / entradas", "esperado", "observado", "estado", "evidencia"])
    w.writerows(filas)
src = EV / f"anexoe{SUF}" / "ANEXO_E_resultados_por_corte.csv"
if src.exists():
    (RAIZ / "anexos" / f"Anexo_E_resultados_bigquery{SUF}.csv").write_text(src.read_text(encoding="utf-8"), encoding="utf-8-sig")
print(f"{len(filas)} filas en Anexo C; Anexo E {'copiado' if src.exists() else 'pendiente (no hay ejecución en BigQuery)'}")
