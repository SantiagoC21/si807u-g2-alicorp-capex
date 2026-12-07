"""Cálculo independiente del Anexo E (sin SQL ni motor de base de datos).

Lee los mismos archivos de datos/anexoe y aplica las reglas del anexo escritas a mano en Python.
Sirve como 'cálculo independiente' para conciliar contra el SQL ejecutado en la nube. No es evidencia
de ejecución en la nube.

Uso: python3 independiente/calc_anexo_e.py
"""
import csv
import json
from decimal import Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "datos" / "anexoe"
CORTES = [("C0", "L0"), ("C1", "L1"), ("C2", "L2"), ("C3", "L3")]


def _leer_lote(lote):
    d = DATOS / lote
    ventas = list(csv.DictReader(open(d / "ventas.csv", encoding="utf-8"))) if (d / "ventas.csv").exists() else []
    dev = [json.loads(l) for l in open(d / "devoluciones.jsonl", encoding="utf-8")] if (d / "devoluciones.jsonl").exists() else []
    sedes = list(csv.DictReader(open(d / "sedes.csv", encoding="utf-8"))) if (d / "sedes.csv").exists() else []
    return ventas, dev, sedes


def region(sedes, sede, fecha):
    for s in sedes:
        if s["sede"] == sede and s["vigente_desde"] <= fecha and (not s["vigente_hasta"] or fecha < s["vigente_hasta"]):
            return s["region"]
    return None


def calcular():
    ventas, devol, sedes, cuarentena, salida, conciliacion = {}, {}, [], [], {}, {}
    for corte, lote in CORTES:
        v_l, d_l, s_l = _leer_lote(lote)
        sedes += s_l
        res = {"INSERTADA": 0, "ACTUALIZADA": 0, "OMITIDA": 0, "RECHAZADA": 0}
        vistos = set()
        for f in v_l:
            fila = tuple(f.values())
            imp, ver = Decimal(f["importe"]), int(f["version"])
            if fila in vistos:
                res["OMITIDA"] += 1
                continue
            vistos.add(fila)
            if imp <= 0:
                res["RECHAZADA"] += 1
                cuarentena.append((lote, f["linea"], "importe <= 0"))
                continue
            previo = ventas.get(f["linea"])
            if previo is None:
                res["INSERTADA"] += 1
                ventas[f["linea"]] = {**f, "importe": imp, "version": ver}
            elif ver > previo["version"]:
                res["ACTUALIZADA"] += 1
                ventas[f["linea"]] = {**f, "importe": imp, "version": ver}
            else:
                res["OMITIDA"] += 1
        conciliacion[(lote, "ventas")] = res
        res = {"INSERTADA": 0, "OMITIDA": 0, "RECHAZADA": 0}
        for e in d_l:
            imp = Decimal(e["importe"])
            if imp <= 0 or e["linea"] not in ventas:
                res["RECHAZADA"] += 1
                cuarentena.append((lote, e["evento"], "importe o línea inválida"))
            elif e["evento"] in devol:
                res["OMITIDA"] += 1
            else:
                res["INSERTADA"] += 1
                devol[e["evento"]] = {**e, "importe": imp}
        conciliacion[(lote, "devoluciones")] = res
        meses = {}
        for v in ventas.values():
            m = v["fecha_venta"][:7]
            meses.setdefault(m, [Decimal("0"), Decimal("0")])[0] += v["importe"]
        for d in devol.values():
            m = d["fecha_devolucion"][:7]
            meses.setdefault(m, [Decimal("0"), Decimal("0")])[1] += d["importe"]
        salida[corte] = {m: {"k1_bruto": b, "devuelto": dv, "k2_neto": b - dv} for m, (b, dv) in sorted(meses.items())}
    regiones = {e: region(sedes, ventas[d["linea"]]["sede"], d["fecha_devolucion"]) for e, d in devol.items()}
    return {"cortes": salida, "conciliacion": conciliacion, "cuarentena": cuarentena, "region_devolucion": regiones}


if __name__ == "__main__":
    r = calcular()
    print("Corte | Mes     | K1 bruto | Devuelto | K2 neto")
    for corte, meses in r["cortes"].items():
        for m, x in meses.items():
            print(f"{corte}    | {m} | {x['k1_bruto']:8.2f} | {x['devuelto']:8.2f} | {x['k2_neto']:7.2f}")
    print("Conciliación por lote:", {f"{k[0]}-{k[1]}": v for k, v in r["conciliacion"].items()})
    print("Cuarentena:", r["cuarentena"])
    print("Región histórica de cada devolución:", r["region_devolucion"])
