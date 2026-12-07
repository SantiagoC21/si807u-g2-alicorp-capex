"""Generador reproducible de lotes para la PC3 (Grupo 2, CAPEX Alicorp).

Semilla fija: 20261123. Con la misma semilla y los mismos archivos de fuente/ se obtienen
exactamente los mismos archivos (ver datos/MANIFIESTO.csv con los MD5).

Espacios que genera:
  propio  : caso CAPEX. F1, F3 y PB salen del libro del caso; F2 (ajustes) es SIMULADA.
  prueba  : copia del caso propio + un L1 defectuoso (sin la columna monto) para P5.
  anexoe  : datos de control del Anexo E de la guía, transcritos tal cual.

Reglas de simulación de F2 (ajustes de ejecución CAPEX):
  - Por cada mes de negocio se eligen 20 OI con monto real >= 5 en ese mes.
  - importe = monto real del mes x U(0,05; 0,30), redondeado a 2 decimales.
  - tipo_ajuste: REVERSION_VALORIZACION 60 %, RECLASIFICACION_A_GASTO 30 %, ANULACION_OC 10 %.
  - fecha_evento: día aleatorio del mes; fecha_actualizacion_origen: 0 a 2 días después.
  - usuario_registro: seudónimo (no hay personas reales).
  - L1 incluye 2 ajustes inválidos (importe 0 y OI inexistente).
  - L2 incluye 2 ajustes tardíos con fecha de negocio de febrero (período ya publicado).
Reglas simuladas de F3 (catálogo): todas las OI vigentes desde 2026-01-01; en L1 llegan 3 OI
reclasificadas de Discrecional a Mitigación de riesgo con vigencia desde 2026-04-01.
"""
import csv
import hashlib
import json
import random
import shutil
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path

SEMILLA = 20261123
RAIZ = Path(__file__).resolve().parents[1]
FUENTE = RAIZ / "fuente"
DATOS = RAIZ / "datos"

CAB_F1 = ["oi", "anio", "nro_mes", "monto", "version", "fecha_actualizacion_origen"]
CAB_F3 = ["oi", "nombre_proyecto", "frente", "clasificacion", "tipo_objetivo", "sociedad", "pais",
          "tipo_inversion", "estado", "anio_inicio", "prioridad", "area_solicitante", "moneda",
          "vigente_desde", "fecha_actualizacion_origen"]
CAB_PB = ["oi", "anio", "nro_mes", "monto_pb", "version", "fecha_actualizacion_origen"]
TIPOS = [("REVERSION_VALORIZACION", 0.6), ("RECLASIFICACION_A_GASTO", 0.3), ("ANULACION_OC", 0.1)]


def leer_csv(ruta):
    with open(ruta, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def escribir_csv(ruta, cab, filas):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cab)
        w.writerows(filas)


def escribir_jsonl(ruta, registros):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        for r in registros:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def tipo_al_azar(rng):
    x, acum = rng.random(), 0.0
    for t, p in TIPOS:
        acum += p
        if x < acum:
            return t
    return TIPOS[-1][0]


def generar_propio():
    rng = random.Random(SEMILLA)
    real = leer_csv(FUENTE / "real_2026.csv")
    pb = leer_csv(FUENTE / "pb_2026.csv")
    cat = leer_csv(FUENTE / "atributos_oi.csv")
    moneda = {c["oi"]: c["moneda"] for c in cat}
    clasif = {c["oi"]: c["clasificacion"] for c in cat}
    monto = {(r["oi"], int(r["nro_mes"])): int(r["monto"]) for r in real}
    base = DATOS / "propio"
    if base.exists():
        shutil.rmtree(base)

    def filas_real(mes, fecha_act):
        return [[r["oi"], r["anio"], r["nro_mes"], r["monto"], 1, fecha_act]
                for r in real if int(r["nro_mes"]) == mes]

    def ajustes_mes(mes, n=20):
        candidatos = sorted(oi for (oi, m), v in monto.items() if m == mes and v >= 5)
        elegidas = rng.sample(candidatos, n)
        dias = monthrange(2026, mes)[1]
        regs = []
        for k, oi in enumerate(sorted(elegidas), start=1):
            fe = date(2026, mes, rng.randint(1, dias))
            fa = min(fe + timedelta(days=rng.randint(0, 2)), date(2026, mes, dias) + timedelta(days=3))
            imp = round(monto[(oi, mes)] * rng.uniform(0.05, 0.30), 2)
            regs.append({"evento_id": f"AJ-2026{mes:02d}-{k:03d}", "oi": oi,
                         "fecha_evento": fe.isoformat(), "tipo_ajuste": tipo_al_azar(rng),
                         "importe": f"{max(imp, 0.10):.2f}", "moneda": moneda[oi],
                         "version": 1, "fecha_actualizacion_origen": fa.isoformat(),
                         "usuario_registro": "u_" + hashlib.sha1(f"{SEMILLA}-{mes}-{k}".encode()).hexdigest()[:8]})
        return regs

    # ---- L0: ene-mar 2026 ----
    l0 = []
    for mes in (1, 2, 3):
        l0 += filas_real(mes, date(2026, mes + 1, 5).isoformat())
    escribir_csv(base / "L0" / "f1_real.csv", CAB_F1, l0)
    escribir_jsonl(base / "L0" / "f2_ajustes.jsonl", ajustes_mes(1) + ajustes_mes(2) + ajustes_mes(3))
    escribir_csv(base / "L0" / "f3_catalogo.csv", CAB_F3,
                 [[c[k] for k in CAB_F3[:-2]] + ["2026-01-01", "2026-01-02"] for c in cat])
    escribir_csv(base / "L0" / "f4_pb.csv", CAB_PB,
                 [[p["oi"], p["anio"], p["nro_mes"], p["monto_pb"], 1, "2025-12-15"] for p in pb])

    # ---- L1: abril + duplicado + actualización + inválidos ----
    l1 = filas_real(4, "2026-05-05")
    dup = list(rng.choice(l1))
    oi_upd = rng.choice(sorted(oi for (oi, m), v in monto.items() if m == 3 and v >= 20))
    upd = [oi_upd, "2026", "3", str(round(monto[(oi_upd, 3)] * 1.15)), 2, "2026-05-03"]
    oi_neg, oi_m14 = rng.sample(sorted(c["oi"] for c in cat), 2)
    invalidas = [["OI09999", "2026", "4", "35", 1, "2026-05-05"],      # OI inexistente
                 [oi_neg, "2026", "4", "-5", 2, "2026-05-05"],          # monto negativo
                 [oi_m14, "2026", "14", "12", 1, "2026-05-05"]]         # mes fuera de dominio
    escribir_csv(base / "L1" / "f1_real.csv", CAB_F1, l1 + [dup, upd] + invalidas)
    aj1 = ajustes_mes(4)
    ok_oi = aj1[0]["oi"]
    aj1 += [{**aj1[0], "evento_id": "AJ-202604-901", "importe": "0.00"},
            {**aj1[1], "evento_id": "AJ-202604-902", "oi": "OI09998"}]
    escribir_jsonl(base / "L1" / "f2_ajustes.jsonl", aj1)
    reclas = sorted(rng.sample(sorted(oi for oi in clasif if clasif[oi] == "Discrecional"
                                      and monto.get((oi, 2), 0) >= 5 and monto.get((oi, 4), 0) >= 5), 3))
    delta = []
    for c in cat:
        if c["oi"] in reclas:
            fila = [c[k] for k in CAB_F3[:-2]] + ["2026-04-01", "2026-04-28"]
            fila[CAB_F3.index("clasificacion")] = "Mitigación de riesgo"
            delta.append(fila)
    escribir_csv(base / "L1" / "f3_catalogo.csv", CAB_F3, delta)

    # ---- L2: ajustes tardíos de febrero ----
    otra = rng.choice(sorted(oi for (oi, m), v in monto.items() if m == 2 and v >= 20 and oi not in reclas))
    tardios = []
    for k, (oi, dia) in enumerate([(reclas[0], 20), (otra, 25)], start=1):
        tardios.append({"evento_id": f"AJ-202602-9{k:02d}", "oi": oi, "fecha_evento": f"2026-02-{dia}",
                        "tipo_ajuste": "REVERSION_VALORIZACION",
                        "importe": f"{round(monto[(oi, 2)] * 0.25, 2):.2f}", "moneda": moneda[oi],
                        "version": 1, "fecha_actualizacion_origen": "2026-05-10",
                        "usuario_registro": "u_tardio0" + str(k)})
    escribir_jsonl(base / "L2" / "f2_ajustes.jsonl", tardios)

    # ---- L3: mayo en ambos hechos ----
    escribir_csv(base / "L3" / "f1_real.csv", CAB_F1, filas_real(5, "2026-06-05"))
    escribir_jsonl(base / "L3" / "f2_ajustes.jsonl", ajustes_mes(5))

    return {"actualizacion_marzo": oi_upd, "duplicado": dup[0], "monto_negativo": oi_neg,
            "mes_14": oi_m14, "reclasificadas": reclas, "tardio_reclasificada": reclas[0],
            "tardio_otra": otra, "ajuste_valido_con_copia_importe0": ok_oi}


def generar_prueba():
    base = DATOS / "prueba"
    if base.exists():
        shutil.rmtree(base)
    shutil.copytree(DATOS / "propio" / "L0", base / "L0")
    shutil.copytree(DATOS / "propio" / "L1", base / "L1")
    shutil.copytree(DATOS / "propio" / "L1", base / "L1_sin_monto")
    filas = list(csv.reader(open(base / "L1" / "f1_real.csv", encoding="utf-8")))
    i = filas[0].index("monto")
    escribir_csv(base / "L1_sin_monto" / "f1_real.csv", filas[0][:i] + filas[0][i + 1:],
                 [f[:i] + f[i + 1:] for f in filas[1:]])


def generar_anexoe():
    base = DATOS / "anexoe"
    if base.exists():
        shutil.rmtree(base)
    cab = ["linea", "fecha_venta", "sede", "producto", "canal", "version", "importe"]
    escribir_csv(base / "L0" / "ventas.csv", cab, [
        ["V01", "2026-01-10", "S1", "P1", "WEB", 1, "100.00"],
        ["V02", "2026-02-10", "S1", "P1", "WEB", 1, "120.00"],
        ["V03", "2026-03-10", "S1", "P2", "TIENDA", 1, "80.00"],
        ["V04", "2026-03-12", "S2", "P1", "WEB", 1, "40.00"]])
    escribir_csv(base / "L1" / "ventas.csv", cab, [
        ["V04", "2026-03-12", "S2", "P1", "WEB", 2, "50.00"],
        ["V05", "2026-03-20", "S1", "P2", "WEB", 1, "30.00"],
        ["V05", "2026-03-20", "S1", "P2", "WEB", 1, "30.00"],
        ["V06", "2026-03-21", "S2", "P1", "WEB", 1, "-5.00"]])
    escribir_csv(base / "L3" / "ventas.csv", cab, [
        ["V07", "2026-03-25", "S2", "P2", "TIENDA", 1, "20.00"]])

    def dev(e, l, f, i):
        return {"evento": e, "linea": l, "fecha_devolucion": f, "importe": i}
    escribir_jsonl(base / "L0" / "devoluciones.jsonl", [
        dev("D01", "V02", "2026-02-15", "10.00"), dev("D02", "V02", "2026-02-16", "5.00"),
        dev("D03", "V04", "2026-03-15", "8.00")])
    escribir_jsonl(base / "L2" / "devoluciones.jsonl", [dev("D04", "V02", "2026-02-20", "4.00")])
    escribir_jsonl(base / "L3" / "devoluciones.jsonl", [dev("D05", "V07", "2026-03-26", "5.00")])
    escribir_csv(base / "L0" / "sedes.csv", ["sede", "region", "vigente_desde", "vigente_hasta"], [
        ["S1", "Norte", "2026-01-01", "2026-03-01"], ["S1", "Centro", "2026-03-01", ""],
        ["S2", "Sur", "2026-01-01", ""]])


def manifiesto():
    filas = []
    for ruta in sorted(DATOS.rglob("*")):
        if ruta.is_file() and len(ruta.relative_to(DATOS).parts) == 3:
            datos = ruta.read_bytes()
            n = datos.count(b"\n") - (1 if ruta.suffix == ".csv" else 0)
            rel = ruta.relative_to(DATOS).parts
            filas.append([rel[0], rel[1], ruta.name, n, len(datos), hashlib.md5(datos).hexdigest()])
    escribir_csv(DATOS / "MANIFIESTO.csv", ["espacio", "lote", "archivo", "filas_datos", "bytes", "md5"], filas)
    return filas


if __name__ == "__main__":
    claves = generar_propio()
    generar_prueba()
    generar_anexoe()
    (DATOS / "claves_simulacion.json").write_text(json.dumps(claves, indent=2, ensure_ascii=False), encoding="utf-8")
    for f in manifiesto():
        print(*f)
    print("Registros clave de la simulación:", json.dumps(claves, ensure_ascii=False))
