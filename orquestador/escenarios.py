"""Escenarios de prueba P1-P8. Cada prueba registra lote, intento, corte, esperado, observado y estado
en {control}.pruebas (nube) y en evidencias/<motor>/<espacio>/pruebas.csv (copia local).

El 'esperado' sale de los cálculos independientes en Python (carpeta independiente/), no del SQL.
"""
import csv
import json
import sys
from decimal import Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "independiente"))
import calc_anexo_e  # noqa: E402
import calc_propio  # noqa: E402

CENT = Decimal("0.01")
TOL_RAZON = Decimal("0.0001")  # 0,01 puntos porcentuales; fijada antes de ejecutar


def D(x):
    return None if x is None else Decimal(str(x))


def cents(x):
    return None if x is None else D(x).quantize(CENT)


def registrar(esp, prueba, r, entradas, consulta, esperado, observado, ok, evidencia=""):
    from pc3 import ahora
    fila = {"espacio": esp.nombre, "prueba": prueba, "lote_id": esp.ctx["lote"], "intento_id": r.get("intento"),
            "corte_publicado": r.get("corte"), "entradas": entradas, "consulta": consulta,
            "esperado": esperado, "observado": observado, "estado": "CONFORME" if ok else "NO CONFORME",
            "evidencia": evidencia or f"{esp.ds['control']}.pruebas; {esp.dir_ev.name}/pruebas.csv",
            "ts": ahora()}
    esp._csv("pruebas.csv", fila)
    esp.cargar(f"{esp.ds['control']}.pruebas", [fila], f"prueba_{prueba}")
    print(f"\n>>> {prueba} [{fila['estado']}] intento {fila['intento_id']} · corte {fila['corte_publicado']}\n"
          f"    esperado: {esperado}\n    observado: {observado}")
    return ok


def _sin_ceros(d):
    return {k: v for k, v in d.items() if v}



def _pausa(esp, corte):
    if esp.pausa_p8:
        input(f"\n*** P8 en pausa: el candidato está incompleto y el puntero sigue en {corte}. Actualiza Power BI "
              f"(dataset {esp.ds['bi']}), toma la captura con el corte visible y presiona Enter para reintentar... ")

# ---------------------------------------------------------------- Anexo E
def _k_anexoe(esp, archivo=None):
    filas = esp.consultar("SELECT corte_id, periodo, k1_bruto, devuelto, k2_neto FROM {bi}.v_k_mensual ORDER BY periodo",
                          archivo, paso="consulta_k")
    corte = filas[0]["corte_id"] if filas else None
    return corte, {f["periodo"]: (cents(f["k1_bruto"]), cents(f["devuelto"]), cents(f["k2_neto"])) for f in filas}


def _esp_anexoe(calc, corte):
    return {m: (x["k1_bruto"].quantize(CENT), x["devuelto"].quantize(CENT), x["k2_neto"].quantize(CENT))
            for m, x in calc["cortes"][corte].items()}


def _fmt(d):
    return "; ".join(f"{m}: {a}/{b}/{c}" for m, (a, b, c) in sorted(d.items()))


def anexoe(esp):
    calc = calc_anexo_e.calcular()
    esp.init()
    sql_k = "SELECT corte_id, periodo, k1_bruto, devuelto, k2_neto FROM bi.v_k_mensual"
    res = []

    r = esp.lote("L0")
    corte, obs = _k_anexoe(esp, "P1_k_C0.csv")
    e = _esp_anexoe(calc, "C0")
    res.append(registrar(esp, "P1", r, "L0: ventas V01-V04, devoluciones D01-D03, sedes", sql_k,
                         f"corte C0; bruto/devuelto/neto {_fmt(e)}", f"corte {corte}; {_fmt(obs)}",
                         r["estado"] == "PUBLICADO" and corte == "C0" and obs == e))

    r = esp.lote("L1")
    corte, obs = _k_anexoe(esp, "P2_k_C1.csv")
    e = _esp_anexoe(calc, "C1")
    conc_e = _sin_ceros(calc["conciliacion"][("L1", "ventas")])
    conc_o = r.get("conciliacion", {}).get("ventas", {})
    v04 = esp.consultar("SELECT linea_venta, version, importe FROM {bi}.v_ventas_detalle WHERE linea_venta = 'V04'",
                        "P2_V04.csv", paso="p2_v04")
    v06 = esp.consultar("SELECT linea_venta, motivo_rechazo, intento_id FROM {trusted}.ventas_validacion "
                        "WHERE linea_venta = 'V06'", "P2_V06_cuarentena.csv", paso="p2_v06")
    ok = (corte == "C1" and obs == e and conc_o == conc_e and len(v04) == 1 and int(v04[0]["version"]) == 2
          and v06 and all(x["motivo_rechazo"] for x in v06))
    res.append(registrar(esp, "P2", r, "L1: V04 v2, V05 x2, V06 importe -5", sql_k + " + conciliación + cuarentena",
                         f"C1 {_fmt(e)}; conciliación {conc_e}; V04 una vez en v2; V06 en cuarentena",
                         f"{corte} {_fmt(obs)}; conciliación {conc_o}; V04 {[(x['version'], str(x['importe'])) for x in v04]}; "
                         f"V06 {[x['motivo_rechazo'] for x in v06]}", ok))

    antes = obs
    r = esp.lote("L1")
    corte, obs = _k_anexoe(esp, "P3_k_tras_reenvio.csv")
    ok = r["estado"] == "SIN_CAMBIOS" and corte == "C1" and obs == antes and r["intento"].endswith("i2")
    res.append(registrar(esp, "P3", r, "Reenvío de L1 sin cambios", sql_k,
                         "Mismo corte C1, mismos valores, nuevo intento L1-i2 registrado, 0 insertadas y 0 actualizadas",
                         f"estado {r['estado']}; corte {corte}; intento {r['intento']}; conciliación "
                         f"{r.get('conciliacion', {}).get('ventas')}; valores iguales={obs == antes}", ok))

    r = esp.lote("L2")
    corte, obs = _k_anexoe(esp, "P4_k_C2.csv")
    hist = esp.consultar("SELECT corte_id, periodo, k1_bruto, devuelto, k2_neto FROM {bi}.v_k_historial "
                         "ORDER BY corte_id, periodo", "P4_historial.csv", paso="p4_historial")
    h = {(x["corte_id"], x["periodo"]): cents(x["k2_neto"]) for x in hist}
    d04 = esp.consultar("SELECT evento, fecha_devolucion, sede, region_historica, region_actual "
                        "FROM {bi}.v_devoluciones_detalle WHERE evento = 'D04'", "P4_D04.csv", paso="p4_d04")
    cambios = esp.consultar("SELECT * FROM {bi}.v_cambios_ultimo_corte", "P4_cambios.csv", paso="p4_cambios")
    e = _esp_anexoe(calc, "C2")
    ok = (corte == "C2" and obs == e and h[("C1", "2026-01")] == h[("C2", "2026-01")]
          and h[("C1", "2026-02")] - h[("C2", "2026-02")] == Decimal("4.00")
          and d04 and d04[0]["region_historica"] == calc["region_devolucion"]["D04"] == "Norte"
          and [c["clave"] for c in cambios] == ["D04"])
    res.append(registrar(esp, "P4", r, "L2: D04 (V02, 2026-02-20, 4,00)",
                         "bi.v_k_historial, bi.v_devoluciones_detalle, bi.v_cambios_ultimo_corte",
                         "C2: febrero neto baja 4,00 por D04; enero igual (control); D04 en región Norte",
                         f"{corte}; feb C1 {h[('C1', '2026-02')]} -> C2 {h[('C2', '2026-02')]}; ene C1 "
                         f"{h[('C1', '2026-01')]} = C2 {h[('C2', '2026-01')]}; D04 región "
                         f"{d04[0]['region_historica'] if d04 else None}; cambios {[c['clave'] for c in cambios]}", ok))

    r = esp.lote("L3", detener_tras="curated_h1")
    corte, obs = _k_anexoe(esp, "P8a_k_durante_interrupcion.csv")
    cand = esp.consultar("SELECT 'fact_ventas' AS objeto, COUNT(*) AS filas FROM {curated}.fact_ventas WHERE corte_id = 'C3' "
                         "UNION ALL SELECT 'fact_devoluciones', COUNT(*) FROM {curated}.fact_devoluciones WHERE corte_id = 'C3'",
                         "P8a_candidato_C3.csv", paso="p8_candidato")
    cand = {c["objeto"]: int(c["filas"]) for c in cand}
    e2 = _esp_anexoe(calc, "C2")
    ok = r["estado"] == "INTERRUMPIDO" and corte == "C2" and obs == e2 and cand["fact_ventas"] > 0 \
        and cand["fact_devoluciones"] == 0
    res.append(registrar(esp, "P8a", r, "L3 con ventas preparadas y devoluciones sin preparar", sql_k,
                         f"K1 y K2 siguen en C2: {_fmt(e2)}",
                         f"estado {r['estado']}; corte visible {corte}; {_fmt(obs)}; filas candidatas C3 {cand}", ok))
    _pausa(esp, corte)

    marzo_antes = obs.get("2026-03")
    r = esp.lote("L3")
    corte, obs = _k_anexoe(esp, "P8b_k_C3.csv")
    dup = esp.consultar("SELECT (SELECT COUNT(*) - COUNT(DISTINCT linea_venta) FROM {curated}.fact_ventas WHERE corte_id = 'C3') AS dup_ventas, "
                        "(SELECT COUNT(*) - COUNT(DISTINCT evento) FROM {curated}.fact_devoluciones WHERE corte_id = 'C3') AS dup_devoluciones",
                        "P8b_duplicados.csv", paso="p8_dup")[0]
    e3 = _esp_anexoe(calc, "C3")
    ok = r["estado"] == "PUBLICADO" and corte == "C3" and obs == e3 and int(dup["dup_ventas"]) == 0 \
        and int(dup["dup_devoluciones"]) == 0
    res.append(registrar(esp, "P8b", r, "Reintento de L3", sql_k,
                         f"C3 con ambos hechos: {_fmt(e3)}; sin duplicados",
                         f"{corte}; marzo antes {marzo_antes} -> después {obs.get('2026-03')}; duplicados {dup}", ok))

    hist = esp.consultar("SELECT corte_id, periodo, k1_bruto, devuelto, k2_neto FROM {bi}.v_k_historial "
                         "ORDER BY corte_id, periodo", "anexo_e_historial_sql.csv", paso="anexoe_final")
    ruta = esp.dir_ev / "ANEXO_E_resultados_por_corte.csv"
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["corte", "mes", "bruto_independiente", "bruto_sql", "devuelto_independiente", "devuelto_sql",
                    "neto_independiente", "neto_sql", "coincide_al_centavo"])
        for x in hist:
            ind = calc["cortes"][x["corte_id"]][x["periodo"]]
            fila = [x["corte_id"], x["periodo"], f"{ind['k1_bruto']:.2f}", f"{cents(x['k1_bruto'])}",
                    f"{ind['devuelto']:.2f}", f"{cents(x['devuelto'])}", f"{ind['k2_neto']:.2f}", f"{cents(x['k2_neto'])}"]
            fila.append("SI" if fila[2] == fila[3] and fila[4] == fila[5] and fila[6] == fila[7] else "NO")
            w.writerow(fila)
    print(f"\nTabla del Anexo E por corte y mes: {ruta}")
    return res


# ---------------------------------------------------------------- Caso propio
CAMPOS = ["k1_ejecucion_bruta", "k2_ajustes_mes", "k2_ejecucion_neta", "k3_avance_acum", "k4_variacion_mensual",
          "k5_num_ajustes_tardios", "k5_tasa_ajuste_tardio", "k6_participacion_no_discrecional"]
RAZONES = {"k3_avance_acum", "k4_variacion_mensual", "k5_tasa_ajuste_tardio", "k6_participacion_no_discrecional"}


def _kpi_propio(esp, archivo=None):
    filas = esp.consultar("SELECT * FROM {bi}.v_kpi_mensual ORDER BY moneda, periodo", archivo, paso="consulta_kpi")
    corte = filas[0]["corte_id"] if filas else None
    return corte, {(f["periodo"], f["moneda"]): f for f in filas}


def _comparar(obs, esperado, campos=CAMPOS):
    difs = []
    for k, e in esperado.items():
        o = obs.get(k)
        if o is None:
            difs.append(f"{k}: falta en SQL")
            continue
        for c in campos:
            ve, vo = e[c], o[c]
            if ve is None or vo is None:
                if not (ve is None and vo is None):
                    difs.append(f"{k} {c}: {ve} vs {vo}")
            elif c in RAZONES:
                if abs(D(ve) - D(vo)) > TOL_RAZON:
                    difs.append(f"{k} {c}: {ve:.6f} vs {D(vo):.6f}")
            elif cents(ve) != cents(vo):
                difs.append(f"{k} {c}: {cents(ve)} vs {cents(vo)}")
    if set(obs) != set(esperado):
        difs.append(f"claves distintas: {sorted(set(obs) ^ set(esperado))}")
    return difs


def propio(esp, carpeta="propio"):
    calc = calc_propio.calcular(carpeta)
    claves = json.loads((RAIZ / "datos" / "claves_simulacion.json").read_text(encoding="utf-8"))
    esp.init()
    sql_k = "SELECT * FROM bi.v_kpi_mensual"
    res = []

    r = esp.lote("L0")
    corte, obs = _kpi_propio(esp, "P1_kpi_C0.csv")
    difs = _comparar(obs, calc["cortes"]["C0"])
    res.append(registrar(esp, "P1", r, "L0: F1 ene-mar (1 500), F2 60 eventos, F3 500 OI, PB 6 500", sql_k,
                         f"C0; 6 KPIs x {len(calc['cortes']['C0'])} combinaciones mes-moneda iguales al cálculo independiente",
                         f"{corte}; diferencias {len(difs)}: {difs[:3]}", r["estado"] == "PUBLICADO" and corte == "C0" and not difs))

    r = esp.lote("L1")
    corte, obs = _kpi_propio(esp, "P2_kpi_C1.csv")
    difs = _comparar(obs, calc["cortes"]["C1"])
    conc_ok, txt = True, []
    for fuente in ("f1_real", "f2_ajustes", "f3_catalogo"):
        e = _sin_ceros(calc["conciliacion"][("L1", fuente)])
        o = r.get("conciliacion", {}).get(fuente, {})
        conc_ok &= e == o
        txt.append(f"{fuente} {o}")
    upd = esp.consultar(f"SELECT oi, periodo, version_registro, monto_real FROM {{bi}}.v_ejecucion_detalle "
                        f"WHERE oi = '{claves['actualizacion_marzo']}' AND periodo = '2026-03'", "P2_actualizacion.csv",
                        paso="p2_upd")
    cuar = esp.consultar("SELECT 'f1_real' AS fuente, oi AS clave, motivo_rechazo FROM {trusted}.f1_real_validacion "
                         "WHERE lote_id = 'L1' AND motivo_rechazo IS NOT NULL "
                         "UNION ALL SELECT 'f2_ajustes', evento_id, motivo_rechazo FROM {trusted}.f2_ajustes_validacion "
                         "WHERE lote_id = 'L1' AND motivo_rechazo IS NOT NULL", "P2_cuarentena.csv", paso="p2_cuar")
    ok = (corte == "C1" and not difs and conc_ok and len(upd) == 1 and int(upd[0]["version_registro"]) == 2
          and len({(c["fuente"], c["clave"]) for c in cuar}) == 5)
    res.append(registrar(esp, "P2", r, "L1: abril + 1 duplicado + actualización de marzo + 3 F1 y 2 F2 inválidos + 3 OI reclasificadas",
                         sql_k + " + conciliación + cuarentena",
                         "C1; F1 insert 500 / actualiza 1 / omite 1 / rechaza 3; F2 insert 20 / rechaza 2; F3 insert 3; "
                         "la actualización aparece una sola vez (v2); 5 filas en cuarentena",
                         f"{corte}; {'; '.join(txt)}; actualización {[(u['version_registro'], str(u['monto_real'])) for u in upd]}; "
                         f"cuarentena {[(c['clave'], c['motivo_rechazo']) for c in cuar]}; diferencias KPI {len(difs)}", ok))

    antes = obs
    r = esp.lote("L1")
    corte, obs = _kpi_propio(esp, "P3_kpi_tras_reenvio.csv")
    igual = not _comparar(obs, {k: {c: v[c] for c in CAMPOS} for k, v in antes.items()})
    ok = r["estado"] == "SIN_CAMBIOS" and corte == "C1" and igual
    res.append(registrar(esp, "P3", r, "Reenvío de L1 sin cambios", sql_k,
                         "Mismo corte C1 y mismos KPIs; nuevo intento registrado; 0 insertadas y 0 actualizadas",
                         f"estado {r['estado']}; corte {corte}; intento {r['intento']}; KPIs iguales={igual}; "
                         f"conciliación {r.get('conciliacion')}", ok))

    r = esp.lote("L2")
    corte, obs = _kpi_propio(esp, "P4_kpi_C2.csv")
    difs = _comparar(obs, calc["cortes"]["C2"])
    hist = esp.consultar("SELECT corte_id, periodo, moneda, k2_ejecucion_neta FROM {bi}.v_kpi_historial "
                         "WHERE corte_id IN ('C1', 'C2') ORDER BY moneda, periodo, corte_id", "P4_historial.csv", paso="p4_hist")
    h = {(x["corte_id"], x["periodo"], x["moneda"]): cents(x["k2_ejecucion_neta"]) for x in hist}
    dif_feb = {m: h[("C1", "2026-02", m)] - h[("C2", "2026-02", m)] for m in ("PEN", "USD")}
    ene_igual = all(h[("C1", "2026-01", m)] == h[("C2", "2026-01", m)] for m in ("PEN", "USD"))
    tard = esp.consultar("SELECT evento_id, oi, fecha_evento, importe, moneda, clasificacion_historica, clasificacion_actual "
                         "FROM {bi}.v_ajustes_detalle WHERE es_tardio ORDER BY evento_id", "P4_tardios_scd.csv", paso="p4_tard")
    esperado_feb = {m: cents(calc["cortes"]["C1"][("2026-02", m)]["k2_ejecucion_neta"]
                             - calc["cortes"]["C2"][("2026-02", m)]["k2_ejecucion_neta"]) for m in ("PEN", "USD")}
    scd = [t for t in tard if t["oi"] == claves["tardio_reclasificada"]]
    ok = (corte == "C2" and not difs and ene_igual and dif_feb == esperado_feb and scd
          and scd[0]["clasificacion_historica"] == "Discrecional" and scd[0]["clasificacion_actual"] == "Mitigación de riesgo")
    cambios = esp.consultar("SELECT * FROM {bi}.v_cambios_ultimo_corte", "P4_cambios.csv", paso="p4_cambios")
    res.append(registrar(esp, "P4", r, "L2: 2 ajustes con fecha de febrero llegados en mayo",
                         "bi.v_kpi_historial, bi.v_ajustes_detalle, bi.v_cambios_ultimo_corte",
                         f"C2; neto feb baja {esperado_feb}; enero igual; el ajuste de {claves['tardio_reclasificada']} "
                         "queda en la versión Discrecional aunque hoy sea Mitigación de riesgo",
                         f"{corte}; baja feb {dif_feb}; enero igual={ene_igual}; SCD {[(t['evento_id'], t['clasificacion_historica'], t['clasificacion_actual']) for t in scd]}; "
                         f"registros que explican la diferencia {[c['clave'] for c in cambios]}", ok))

    r = esp.lote("L3", detener_tras="curated_h1")
    corte, obs = _kpi_propio(esp, "P8a_kpi_durante_interrupcion.csv")
    difs = _comparar(obs, calc["cortes"]["C2"])
    cand = esp.consultar("SELECT 'fact_ejecucion' AS objeto, COUNT(*) AS filas FROM {curated}.fact_ejecucion WHERE corte_id = 'C3' "
                         "UNION ALL SELECT 'fact_ajuste', COUNT(*) FROM {curated}.fact_ajuste WHERE corte_id = 'C3'",
                         "P8a_candidato_C3.csv", paso="p8_cand")
    cand = {c["objeto"]: int(c["filas"]) for c in cand}
    ok = r["estado"] == "INTERRUMPIDO" and corte == "C2" and not difs and cand["fact_ejecucion"] > 0 and cand["fact_ajuste"] == 0
    res.append(registrar(esp, "P8a", r, "L3: ejecución de mayo preparada; ajustes sin preparar", sql_k,
                         "Los seis KPIs siguen en C2 (iguales al cálculo independiente de C2)",
                         f"estado {r['estado']}; corte visible {corte}; diferencias {len(difs)}; filas candidatas C3 {cand}", ok))
    _pausa(esp, corte)

    r = esp.lote("L3")
    corte, obs = _kpi_propio(esp, "P8b_kpi_C3.csv")
    difs = _comparar(obs, calc["cortes"]["C3"])
    dup = esp.consultar("SELECT (SELECT COUNT(*) - COUNT(DISTINCT CONCAT(oi, '|', CAST(mes AS STRING))) FROM {curated}.fact_ejecucion "
                        "WHERE corte_id = 'C3') AS dup_ejecucion, (SELECT COUNT(*) - COUNT(DISTINCT evento_id) "
                        "FROM {curated}.fact_ajuste WHERE corte_id = 'C3') AS dup_ajuste", "P8b_duplicados.csv", paso="p8_dup")[0]
    ok = r["estado"] == "PUBLICADO" and corte == "C3" and not difs and int(dup["dup_ejecucion"]) == 0 and int(dup["dup_ajuste"]) == 0
    res.append(registrar(esp, "P8b", r, "Reintento de L3", sql_k, "C3 con ambos hechos; KPIs iguales al cálculo independiente; sin duplicados",
                         f"{corte}; diferencias {len(difs)}; duplicados {dup}", ok))

    # P6: conciliación de dos KPIs críticos (K2 neto y K3 avance) entre cálculo independiente y SQL.
    ruta = esp.dir_ev / "P6_conciliacion_kpis.csv"
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["corte", "periodo", "moneda", "kpi", "independiente", "sql", "tablero_power_bi", "tolerancia", "coincide_sql"])
        n_ok = n = 0
        for (per, mon), e in sorted(calc["cortes"]["C3"].items()):
            o = obs[(per, mon)]
            for kpi, tol in (("k2_ejecucion_neta", "0,00 (al centavo)"), ("k3_avance_acum", "0,0001")):
                if kpi == "k2_ejecucion_neta":
                    vi, vs = cents(e[kpi]), cents(o[kpi])
                    igual = vi == vs
                else:
                    vi, vs = D(e[kpi]).quantize(Decimal("0.000001")), D(o[kpi]).quantize(Decimal("0.000001"))
                    igual = abs(vi - vs) <= TOL_RAZON
                n += 1
                n_ok += igual
                w.writerow(["C3", per, mon, kpi, vi, vs, "(anotar valor del tablero)", tol, "SI" if igual else "NO"])
    res.append(registrar(esp, "P6", {"intento": r["intento"], "corte": corte}, "Corte C3; todos los meses; PEN y USD por separado",
                         sql_k, "K2 al centavo y K3 con tolerancia 0,0001 entre cálculo independiente y SQL; "
                         "el valor del tablero se anota en P6_conciliacion_kpis.csv",
                         f"{n_ok} de {n} comparaciones coinciden; archivo {ruta.name}", n_ok == n))

    for vista in ("v_kpi_mensual", "v_kpi_historial", "v_periodos_revisados", "v_cambios_ultimo_corte"):
        esp.consultar(f"SELECT * FROM {{bi}}.{vista}", f"final_{vista}.csv", paso=f"final_{vista}")
    return res


def prueba_p5(esp):
    esp.init()
    res = []
    r0 = esp.lote("L0")
    r = esp.lote("L1", origen=str(RAIZ / "datos" / "prueba" / "L1_sin_monto"))
    vig = esp.corte_vigente()
    ok = r["estado"] == "RECHAZADO_ESQUEMA" and "monto" in r.get("motivo", "") and vig and vig["corte_id"] == r0["corte"]
    res.append(registrar(esp, "P5a", r, "L1 con f1_real.csv sin la columna obligatoria monto", "control.lote_archivo / bitacora",
                         f"Archivo rechazado por esquema con motivo; se conserva el último corte válido {r0['corte']}",
                         f"estado {r['estado']}; motivo {r.get('motivo')}; corte vigente {vig['corte_id'] if vig else None}", ok))
    r = esp.lote("L1")
    ok = r["estado"] == "PUBLICADO" and r["corte"] == "C1"
    res.append(registrar(esp, "P5b", r, "L1 corregido (mismo lote, nuevo intento) en el entorno de prueba", "control.bitacora",
                         "Recuperación: el lote corregido se publica como C1", f"estado {r['estado']}; corte {r['corte']}; intento {r['intento']}", ok))
    return res


def ejecutar(esp):
    if esp.nombre == "anexoe":
        res = anexoe(esp)
    elif esp.nombre == "propio":
        res = propio(esp)
    elif esp.nombre == "prueba":
        res = prueba_p5(esp)
    else:
        raise SystemExit("Escenario no definido")
    esp.volcar()
    print(f"\nResumen {esp.nombre}: {sum(res)} de {len(res)} pruebas conformes "
          f"(detalle en {esp.dir_ev.relative_to(RAIZ) if esp.dir_ev.is_relative_to(RAIZ) else esp.dir_ev}/pruebas.csv)")
