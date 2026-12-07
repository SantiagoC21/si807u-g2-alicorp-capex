"""Extrae del libro del caso (CAPEX - Alicorp.xlsx) solo lo que usa la PC3.

- Real_Proy_2026: solo escenario Real (meses 1-5). La proyección queda fuera del alcance de la PC3.
- PB_2026: completo (13 meses; el mes 13 es carry).
- Atributos_OI: sin campos sensibles. Se excluyen Sponsor (nombre de persona), Usuario Creador,
  Código FAST, Código SAP, Centro Costo, Comentario Operativo y las fechas de creación/modificación.

Uso:  python3 generador/extraer_fuente.py "<ruta al Excel>"
El libro original no se incluye en el paquete porque su hoja de instrucciones contiene correos personales.
"""
import csv
import sys
from pathlib import Path

import openpyxl

RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / "fuente"

COLS_CATALOGO = [
    ("Orden de inversión", "oi"), ("Nombre Proyecto", "nombre_proyecto"), ("Frente", "frente"),
    ("Clasificación", "clasificacion"), ("Tipo Objetivo", "tipo_objetivo"), ("Sociedad", "sociedad"),
    ("País", "pais"), ("Tipo Inversión", "tipo_inversion"), ("Estado", "estado"),
    ("Año Inicio", "anio_inicio"), ("Prioridad", "prioridad"), ("Área Solicitante", "area_solicitante"),
    ("Moneda Original", "moneda"),
]


def main(ruta_excel: str) -> None:
    wb = openpyxl.load_workbook(ruta_excel, read_only=True, data_only=True)
    SALIDA.mkdir(exist_ok=True)

    filas = list(wb["Real_Proy_2026"].iter_rows(values_only=True))
    with open(SALIDA / "real_2026.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["oi", "anio", "nro_mes", "monto"])
        for oi, anio, _mes, nro, esc, monto in filas[1:]:
            if esc == "Real":
                w.writerow([oi, anio, nro, monto])

    filas = list(wb["PB_2026"].iter_rows(values_only=True))
    with open(SALIDA / "pb_2026.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["oi", "anio", "nro_mes", "monto_pb"])
        for oi, anio, _mes, nro, monto in filas[1:]:
            w.writerow([oi, anio, nro, monto])

    filas = list(wb["Atributos_OI"].iter_rows(values_only=True))
    cab = list(filas[0])
    idx = [cab.index(origen) for origen, _ in COLS_CATALOGO]
    with open(SALIDA / "atributos_oi.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow([destino for _, destino in COLS_CATALOGO])
        for fila in filas[1:]:
            w.writerow([str(fila[i]).replace(",", " -") for i in idx])
    print("Extracción lista en", SALIDA)


if __name__ == "__main__":
    main(sys.argv[1])
