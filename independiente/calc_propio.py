"""Cálculo independiente de los seis KPIs del caso propio (sin SQL).

Lee los archivos de datos/<espacio>/L0..L3 y aplica las reglas de los contratos escritas a mano en Python:
máxima versión, duplicados, validaciones, SCD tipo 2 por fecha de negocio y marca de tardío.
Se usa como 'cálculo independiente' en P1, P2, P4, P6 y P8. No es evidencia de ejecución en la nube.

Uso: python3 independiente/calc_propio.py [propio|prueba]
"""
import csv
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CLASIF = {"Discrecional", "Mitigación de riesgo", "Obligatorio"}
TIPOS = {"REVERSION_VALORIZACION", "RECLASIFICACION_A_GASTO", "ANULACION_OC"}
CORTES = [("C0", "L0"), ("C1", "L1"), ("C2", "L2"), ("C3", "L3")]


def _num(x, tipo=Decimal):
    try:
        return tipo(x) if x not in (None, "") else None
    except Exception:
        return None


def _fecha(x):
    try:
        return date.fromisoformat(x) if x else None
    except Exception:
        return None


def calcular(espacio="propio"):
    cfg = json.loads((RAIZ / "config" / "espacios.json").read_text(encoding="utf-8"))["espacios"]["propio"]
    meta = {k: (date.fromisoformat(v["fecha_llegada"]), date.fromisoformat(v["periodo_abierto"]))
            for k, v in cfg["lotes"].items()}
    base = RAIZ / "datos" / espacio
    cat, pb, f1, f2 = {}, {}, {}, {}
    conc, salida = {}, {}

    def versiones(oi):
        return sorted((k[1], v) for k, v in cat.items() if k[0] == oi)

    def version_en(oi, f):
        elegido = None
        for desde, v in versiones(oi):
            if desde <= f:
                elegido = v
        return elegido

    for corte, lote in CORTES:
        llegada, abierto = meta[lote]
        d = base / lote
        # --- F3 catálogo ---
        res = {"INSERTADA": 0, "ACTUALIZADA": 0, "OMITIDA": 0, "RECHAZADA": 0}
        if (d / "f3_catalogo.csv").exists():
            vistos = set()
            for r in csv.DictReader(open(d / "f3_catalogo.csv", encoding="utf-8")):
                t = tuple(r.values())
                if t in vistos:
                    res["OMITIDA"] += 1; continue
                vistos.add(t)
                desde, fa = _fecha(r["vigente_desde"]), _fecha(r["fecha_actualizacion_origen"])
                if any(not v for v in r.values()) or not desde or not fa or r["clasificacion"] not in CLASIF \
                        or r["moneda"] not in ("PEN", "USD") or r["tipo_inversion"] not in ("PI", "API", "Carry") \
                        or fa > llegada:
                    res["RECHAZADA"] += 1; continue
                k = (r["oi"], desde)
                if k not in cat:
                    cat[k] = {**r, "fa": fa}; res["INSERTADA"] += 1
                elif fa > cat[k]["fa"]:
                    cat[k] = {**r, "fa": fa}; res["ACTUALIZADA"] += 1
                else:
                    res["OMITIDA"] += 1
            conc[(lote, "f3_catalogo")] = res
        # --- F4 PB ---
        if (d / "f4_pb.csv").exists():
            res = {"INSERTADA": 0, "ACTUALIZADA": 0, "OMITIDA": 0, "RECHAZADA": 0}
            ois = {k[0] for k in cat}
            for r in csv.DictReader(open(d / "f4_pb.csv", encoding="utf-8")):
                m, monto, ver = _num(r["nro_mes"], int), _num(r["monto_pb"]), _num(r["version"], int)
                if m is None or monto is None or ver is None or not 1 <= m <= 13 or monto < 0 or r["oi"] not in ois:
                    res["RECHAZADA"] += 1; continue
                k = (r["oi"], int(r["anio"]), m)
                if k not in pb:
                    pb[k] = (ver, monto); res["INSERTADA"] += 1
                elif ver > pb[k][0]:
                    pb[k] = (ver, monto); res["ACTUALIZADA"] += 1
                else:
                    res["OMITIDA"] += 1
            conc[(lote, "f4_pb")] = res
        # --- F1 ejecución real ---
        if (d / "f1_real.csv").exists():
            res = {"INSERTADA": 0, "ACTUALIZADA": 0, "OMITIDA": 0, "RECHAZADA": 0}
            vistos = set()
            minimo = {}
            for (oi, desde) in cat:
                minimo[oi] = min(minimo.get(oi, desde), desde)
            for r in csv.DictReader(open(d / "f1_real.csv", encoding="utf-8")):
                t = tuple(r.values())
                anio, m = _num(r.get("anio"), int), _num(r.get("nro_mes"), int)
                monto, ver, fa = _num(r.get("monto")), _num(r.get("version"), int), _fecha(r.get("fecha_actualizacion_origen"))
                valido = None not in (anio, m, monto, ver, fa) and r.get("oi") and anio == 2026 and 1 <= m <= 12 \
                    and monto >= 0 and ver >= 1
                if valido:
                    fm = date(anio, m, 1)
                    valido = r["oi"] in minimo and fm >= minimo[r["oi"]] and fm <= llegada and fa <= llegada
                if not valido:
                    res["RECHAZADA"] += 1; continue
                if t in vistos:
                    res["OMITIDA"] += 1; continue
                vistos.add(t)
                k = (r["oi"], anio, m)
                if k not in f1:
                    f1[k] = {"ver": ver, "monto": monto, "lote": lote}; res["INSERTADA"] += 1
                elif ver > f1[k]["ver"]:
                    f1[k] = {"ver": ver, "monto": monto, "lote": lote}; res["ACTUALIZADA"] += 1
                else:
                    res["OMITIDA"] += 1
            conc[(lote, "f1_real")] = res
        # --- F2 ajustes ---
        if (d / "f2_ajustes.jsonl").exists():
            res = {"INSERTADA": 0, "ACTUALIZADA": 0, "OMITIDA": 0, "RECHAZADA": 0}
            for linea in open(d / "f2_ajustes.jsonl", encoding="utf-8"):
                e = json.loads(linea)
                fe, imp, ver = _fecha(e.get("fecha_evento")), _num(e.get("importe")), _num(e.get("version"), int)
                v = version_en(e.get("oi"), fe) if fe else None
                valido = all(e.get(c) not in (None, "") for c in ("evento_id", "oi", "tipo_ajuste", "moneda")) \
                    and fe and imp is not None and ver is not None and e["tipo_ajuste"] in TIPOS and imp > 0 \
                    and ver >= 1 and v is not None and e["moneda"] == v["moneda"] and fe <= llegada
                if not valido:
                    res["RECHAZADA"] += 1; continue
                k = e["evento_id"]
                if k not in f2:
                    f2[k] = {**e, "fe": fe, "imp": imp, "ver": ver, "lote": lote}; res["INSERTADA"] += 1
                elif ver > f2[k]["ver"]:
                    f2[k] = {**e, "fe": fe, "imp": imp, "ver": ver, "lote": lote}; res["ACTUALIZADA"] += 1
                else:
                    res["OMITIDA"] += 1
            conc[(lote, "f2_ajustes")] = res

        # --- KPIs del corte ---
        cero = Decimal("0")
        acc = {}
        mes_max = max(k[2] for k in f1)
        for (oi, anio, m), r in f1.items():
            v = version_en(oi, date(anio, m, 1))
            a = acc.setdefault((m, v["moneda"]), {"bruto": cero, "aj": cero, "tard": cero, "pb": cero, "nd": cero})
            a["bruto"] += r["monto"]
            if v["clasificacion"] != "Discrecional":
                a["nd"] += r["monto"]
        for e in f2.values():
            v = version_en(e["oi"], e["fe"])
            m = e["fe"].month
            a = acc.setdefault((m, v["moneda"]), {"bruto": cero, "aj": cero, "tard": cero, "pb": cero, "nd": cero})
            a["aj"] += e["imp"]
            if e["fe"].replace(day=1) < meta[e["lote"]][1]:
                a["tard"] += e["imp"]
            if v["clasificacion"] != "Discrecional":
                a["nd"] -= e["imp"]
        for (oi, anio, m), (_, monto) in pb.items():
            if m <= 12 and m <= mes_max:
                v = version_en(oi, date(anio, m, 1))
                a = acc.setdefault((m, v["moneda"]), {"bruto": cero, "aj": cero, "tard": cero, "pb": cero, "nd": cero})
                a["pb"] += monto
        kpis = {}
        for mon in ("PEN", "USD"):
            acum_n = acum_pb = cero
            previo = None
            for m in range(1, mes_max + 1):
                a = acc.get((m, mon))
                if not a:
                    continue
                neto = a["bruto"] - a["aj"]
                acum_n += neto
                acum_pb += a["pb"]
                kpis[(f"2026-{m:02d}", mon)] = {
                    "k1_ejecucion_bruta": a["bruto"], "k2_ajustes_mes": a["aj"], "k2_ejecucion_neta": neto,
                    "k3_num_neto_acum": acum_n, "k3_den_pb_acum": acum_pb,
                    "k3_avance_acum": acum_n / acum_pb if acum_pb else None,
                    "k4_variacion_mensual": (neto - previo) / previo if previo else None,
                    "k5_num_ajustes_tardios": a["tard"],
                    "k5_tasa_ajuste_tardio": a["tard"] / a["bruto"] if a["bruto"] else None,
                    "k6_num_neto_no_discrecional": a["nd"],
                    "k6_participacion_no_discrecional": a["nd"] / neto if neto else None}
                previo = neto
        salida[corte] = kpis
    return {"cortes": salida, "conciliacion": conc}


if __name__ == "__main__":
    esp = sys.argv[1] if len(sys.argv) > 1 else "propio"
    r = calcular(esp)
    for corte, k in r["cortes"].items():
        print(f"== {corte}")
        for (per, mon), x in sorted(k.items(), key=lambda z: (z[0][1], z[0][0])):
            f = lambda v: "-" if v is None else (f"{v:.4f}" if abs(v) < 5 else f"{v:.2f}")
            print(f"  {per} {mon}: K1 {x['k1_ejecucion_bruta']:.2f} | K2 {x['k2_ejecucion_neta']:.2f} | "
                  f"K3 {f(x['k3_avance_acum'])} | K4 {f(x['k4_variacion_mensual'])} | "
                  f"K5 {f(x['k5_tasa_ajuste_tardio'])} | K6 {f(x['k6_participacion_no_discrecional'])}")
    print("Conciliación:", {f"{a}-{b}": v for (a, b), v in r["conciliacion"].items()})
