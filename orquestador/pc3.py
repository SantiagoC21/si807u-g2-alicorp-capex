#!/usr/bin/env python3
"""PC3 · Grupo 2 · Orquestador por lotes (raw -> trusted -> curated -> publicación por corte).

Ejemplos (en Cloud Shell, motor BigQuery):
  python3 orquestador/pc3.py --proyecto MI_PROYECTO init --espacio anexoe
  python3 orquestador/pc3.py --proyecto MI_PROYECTO lote --espacio anexoe --lote L0
  python3 orquestador/pc3.py --proyecto MI_PROYECTO lote --espacio anexoe --lote L3 --detener-tras curated_h1
  python3 orquestador/pc3.py --proyecto MI_PROYECTO escenario --espacio anexoe
Contraste local (no es evidencia en la nube):
  python3 orquestador/pc3.py --motor duckdb escenario --espacio anexoe
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "orquestador"))
from motores import MotorBigQuery, MotorDuckDB, serializar  # noqa: E402

CAPAS = ["raw", "trusted", "curated", "control", "bi"]


class Interrupcion(Exception):
    pass


def ahora():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def cargar_config():
    cfg = json.loads((RAIZ / "config" / "espacios.json").read_text(encoding="utf-8"))
    esp = cfg["espacios"]
    for v in esp.values():
        for campo in ("fuentes", "lotes"):
            if isinstance(v[campo], str) and v[campo].startswith("="):
                v[campo] = esp[v[campo][1:]][campo]
    return cfg


def sentencias(texto):
    partes = re.split(r";\s*(?:\n|$)", texto)
    salida = []
    for p in partes:
        util = "\n".join(l for l in p.splitlines() if l.strip() and not l.strip().startswith("--"))
        if util.strip():
            salida.append(p.strip())
    return salida


def pasos(texto):
    """Divide un archivo SQL en pasos marcados con '-- @paso nombre'."""
    bloques, actual, nombre = [], [], "unico"
    for linea in texto.splitlines():
        m = re.match(r"\s*--\s*@paso\s+(\S+)", linea)
        if m:
            if any(l.strip() and not l.strip().startswith("--") for l in actual):
                bloques.append((nombre, "\n".join(actual)))
            nombre, actual = m.group(1), []
        else:
            actual.append(linea)
    if any(l.strip() and not l.strip().startswith("--") for l in actual):
        bloques.append((nombre, "\n".join(actual)))
    return bloques


class Espacio:
    def __init__(self, motor, nombre, evidencias, sufijo=None, pausa_p8=False):
        self.cfg_global = cargar_config()
        if nombre not in self.cfg_global["espacios"]:
            raise SystemExit(f"Espacio desconocido: {nombre}")
        self.cfg = self.cfg_global["espacios"][nombre]
        self.nombre = nombre
        self.tipo = self.cfg["tipo"]
        self.motor = motor
        prefijo = self.cfg["prefijo"] + (f"_{sufijo}" if sufijo else "")
        self.ds = {c: f"{prefijo}_{c}" for c in CAPAS}
        self.pausa_p8 = pausa_p8
        self.dir_ev = Path(evidencias) / motor.nombre / (nombre + (f"_{sufijo}" if sufijo else ""))
        self.dir_ev.mkdir(parents=True, exist_ok=True)
        self.ctx = {"espacio": nombre, "seq": 0, "lote": "-", "intento": "-"}
        self._pend = {"bitacora": [], "jobs": []}

    # ---------- utilidades ----------
    def render(self, sql, extra=None):
        vals = dict(self.ds)
        vals.update({"seq": self.ctx["seq"]})
        vals.update(extra or {})
        for k, v in vals.items():
            sql = sql.replace("{" + k + "}", str(v))
        resto = re.findall(r"\{[a-z_]+\}", sql)
        if resto:
            raise ValueError(f"Variables sin reemplazar: {set(resto)}")
        return sql

    def etiquetas(self):
        limpio = lambda s: re.sub(r"[^a-z0-9_-]", "_", str(s).lower())[:60]
        return {"curso": "si807u", "grupo": "g2", "espacio": limpio(self.nombre),
                "lote": limpio(self.ctx["lote"]), "intento": limpio(self.ctx["intento"])}

    def q(self, sql, paso, extra=None, cache=True):
        texto = self.render(sql, extra)
        nombre_paso = f"{self.nombre}_{self.ctx['intento']}_{paso}"
        try:
            filas, info = self.motor.ejecutar(texto, nombre_paso, cache=cache, etiquetas=self.etiquetas())
        except Exception as e:
            (self.dir_ev / "ultimo_sql_fallido.sql").write_text(texto, encoding="utf-8")
            raise RuntimeError(f"Falló el paso {paso}: {e}") from e
        self._registrar_job(paso, info)
        return filas

    def _registrar_job(self, paso, info):
        if not info:
            return
        fila = {"espacio": self.nombre, "seq": self.ctx["seq"], "lote_id": self.ctx["lote"],
                "intento_id": self.ctx["intento"], "paso": paso, "motor": self.motor.nombre,
                "job_id": info["job_id"], "bytes_procesados": info["bytes_procesados"],
                "bytes_facturados": info["bytes_facturados"], "duracion_ms": info["duracion_ms"],
                "cache": info["cache"], "ts": ahora()}
        self._pend["jobs"].append(fila)
        self._csv("jobs.csv", fila)

    def cargar(self, tabla_rel, filas, paso):
        info = self.motor.cargar(tabla_rel, filas, paso=f"{self.nombre}_{self.ctx['intento']}_{paso}")
        self._registrar_job(paso, info)

    def _csv(self, nombre, fila):
        ruta = self.dir_ev / nombre
        nuevo = not ruta.exists()
        with open(ruta, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(fila.keys()))
            if nuevo:
                w.writeheader()
            w.writerow({k: serializar(v) for k, v in fila.items()})

    def evento(self, evento, detalle="", fuente=None, corte=None):
        fila = {"espacio": self.nombre, "seq": self.ctx["seq"], "lote_id": self.ctx["lote"],
                "intento_id": self.ctx["intento"], "evento": evento, "fuente": fuente,
                "detalle": detalle, "corte_id": corte, "ts": ahora()}
        self._pend["bitacora"].append(fila)
        self._csv("bitacora.csv", fila)
        print(f"  [{self.nombre} {self.ctx['intento']}] {evento}: {detalle}")

    def volcar(self):
        for tabla, filas in (("bitacora", self._pend["bitacora"]), ("jobs", self._pend["jobs"])):
            if filas:
                pend, self._pend[tabla] = filas, []
                self.motor.cargar(f"{self.ds['control']}.{tabla}", pend, paso=f"{self.nombre}_volcado")

    def leer_sql(self, ruta):
        return (RAIZ / "sql" / ruta).read_text(encoding="utf-8")

    # ---------- init ----------
    def init(self):
        for c in CAPAS:
            self.motor.crear_dataset(self.ds[c])
        for s in sentencias(self.leer_sql("comun/10_ddl_control.sql")):
            self.q(s, "ddl_control")
        for fuente in self.cfg["fuentes"]:
            self.q(f"CREATE TABLE IF NOT EXISTS {{raw}}.{fuente}_lineas (espacio STRING, fuente STRING, "
                   "seq INT64, lote_id STRING, intento_id STRING, archivo STRING, md5_archivo STRING, "
                   "nro_linea INT64, linea STRING, contrato_ok BOOL, ts_ingesta TIMESTAMP)", f"ddl_raw_{fuente}")
        for s in sentencias(self.leer_sql(f"{self.tipo}/10_ddl.sql")):
            self.q(s, "ddl_curated")
        partes = [f"SELECT '{k}' AS lote_id, DATE '{v['fecha_llegada']}' AS fecha_llegada, "
                  f"DATE '{v['periodo_abierto']}' AS periodo_abierto, '{v['descripcion']}' AS descripcion"
                  for k, v in self.cfg["lotes"].items()]
        self.q("CREATE OR REPLACE TABLE {control}.lote_meta AS " + " UNION ALL ".join(partes), "lote_meta")
        n = self.q("SELECT COUNT(*) AS n FROM {curated}.dim_fecha", "dim_fecha_conteo")[0]["n"]
        if n == 0:
            meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "set", "oct", "nov", "dic"]
            d, filas = dt.date(2026, 1, 1), []
            while d.year == 2026:
                filas.append({"fecha": d, "anio": d.year, "nro_mes": d.month, "mes": d.replace(day=1),
                              "periodo": d.strftime("%Y-%m"), "nombre_mes": meses[d.month - 1], "dia": d.day})
                d += dt.timedelta(days=1)
            self.cargar(f"{self.ds['curated']}.dim_fecha", filas, "dim_fecha")
        for s in sentencias(self.leer_sql(f"{self.tipo}/60_vistas.sql")):
            self.q(s, "vistas_bi")
        print(f"Espacio {self.nombre} listo: datasets {', '.join(self.ds.values())}")

    # ---------- contrato ----------
    @staticmethod
    def validar_contrato(contrato, lineas):
        campos = [c["nombre"] for c in contrato["campos"]]
        oblig = [c["nombre"] for c in contrato["campos"] if c["obligatorio"]]
        if not lineas:
            return False, "ESQUEMA: archivo vacío"
        if contrato["formato"] == "csv":
            cab = [x.strip() for x in lineas[0].split(",")]
            if cab[:len(campos)] != campos:
                # PC4: se admite omitir campos OPCIONALES al final del contrato (archivo de una versión anterior).
                n = len(cab)
                if n < len(campos) and cab == campos[:n] and all(c in cab for c in oblig):
                    return True, f"OK; campos opcionales omitidos: {', '.join(campos[n:])}"
                faltan = [c for c in oblig if c not in cab]
                if faltan:
                    return False, f"ESQUEMA: falta el campo obligatorio {', '.join(faltan)}"
                return False, "ESQUEMA: los campos no siguen el orden del contrato"
            extra = cab[len(campos):]
            return True, "OK" + (f"; columnas adicionales admitidas: {', '.join(extra)}" if extra else "")
        objetos = []
        for i, l in enumerate(lineas, start=1):
            try:
                o = json.loads(l)
            except json.JSONDecodeError:
                return False, f"ESQUEMA: la línea {i} no es JSON válido"
            if not isinstance(o, dict):
                return False, f"ESQUEMA: la línea {i} no es un objeto JSON"
            objetos.append(o)
        faltan = [c for c in oblig if all(c not in o for o in objetos)]
        if faltan:
            return False, f"ESQUEMA: falta el campo obligatorio {', '.join(faltan)}"
        return True, "OK"

    # ---------- utilidades de estado ----------
    def proximo_seq(self):
        f = self.q("SELECT COALESCE(MAX(seq), 0) AS m FROM {control}.bitacora", "seq")
        return int(f[0]["m"]) + 1

    def corte_vigente(self):
        f = self.q("SELECT corte_id, estado_hash, lotes, seq FROM {curated}.corte_publicado", "corte_vigente")
        return f[0] if f else None

    def hash_estado(self):
        partes = []
        for fuente in self.cfg["fuentes"]:
            filas = self.q(f"SELECT linea FROM {{trusted}}.{fuente} ORDER BY linea", f"hash_{fuente}")
            partes.append(hashlib.md5("\n".join(r["linea"] for r in filas).encode()).hexdigest())
        return hashlib.md5("|".join(partes).encode()).hexdigest()

    def sql_conciliacion(self, fuente):
        f = self.cfg["fuentes"][fuente]
        k = ", ".join(f["clave"])
        orden = ", ".join(f["orden"])
        cond = lambda a: " AND ".join(f"{a}.{c} = c.{c}" for c in f["clave"])
        return f"""
WITH val AS (SELECT * FROM {{trusted}}.{fuente}_validacion),
cur AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY linea ORDER BY nro_linea) AS ocurrencia FROM val WHERE seq = {{seq}}),
previo AS (SELECT {k}, linea AS linea_previa FROM val WHERE seq < {{seq}} AND motivo_rechazo IS NULL
           QUALIFY ROW_NUMBER() OVER (PARTITION BY {k} ORDER BY {orden}) = 1),
nuevo AS (SELECT {k}, seq AS seq_g, nro_linea AS nro_g FROM val WHERE seq <= {{seq}} AND motivo_rechazo IS NULL
          QUALIFY ROW_NUMBER() OVER (PARTITION BY {k} ORDER BY {orden}) = 1),
clas AS (
  SELECT
    CASE WHEN c.motivo_rechazo IS NOT NULL THEN 'RECHAZADA'
         WHEN c.ocurrencia > 1 THEN 'OMITIDA'
         WHEN n.seq_g = c.seq AND n.nro_g = c.nro_linea AND p.linea_previa IS NULL THEN 'INSERTADA'
         WHEN n.seq_g = c.seq AND n.nro_g = c.nro_linea AND p.linea_previa <> c.linea THEN 'ACTUALIZADA'
         ELSE 'OMITIDA' END AS resultado,
    CASE WHEN c.motivo_rechazo IS NOT NULL THEN c.motivo_rechazo
         WHEN c.ocurrencia > 1 THEN 'Duplicado exacto dentro del archivo'
         WHEN n.seq_g = c.seq AND n.nro_g = c.nro_linea AND p.linea_previa IS NULL THEN 'Clave nueva'
         WHEN n.seq_g = c.seq AND n.nro_g = c.nro_linea AND p.linea_previa <> c.linea THEN 'Versión mayor reemplaza a la vigente'
         WHEN p.linea_previa = c.linea THEN 'Sin cambios: ya registrado en un intento previo'
         ELSE 'Versión menor o igual a la vigente' END AS detalle
  FROM cur c
  LEFT JOIN previo p ON {cond('p')}
  LEFT JOIN nuevo n ON {cond('n')})
SELECT resultado, detalle, COUNT(*) AS filas FROM clas GROUP BY resultado, detalle ORDER BY resultado, detalle"""

    # ---------- lote ----------
    def lote(self, lote, origen=None, detener_tras=None):
        if lote not in self.cfg["lotes"]:
            raise SystemExit(f"Lote {lote} no definido para {self.nombre}")
        origen = Path(origen) if origen else RAIZ / self.cfg["carpeta_datos"] / lote
        if not origen.is_absolute():
            origen = RAIZ / origen
        seq = self.proximo_seq()
        previos = self.q("SELECT COUNT(DISTINCT seq) AS n FROM {control}.bitacora "
                         f"WHERE lote_id = '{lote}' AND evento = 'INICIO'", "intentos_previos")[0]["n"]
        self.ctx.update({"seq": seq, "lote": lote, "intento": f"{lote}-i{int(previos) + 1}"})
        vig = self.corte_vigente()
        corte_vig = vig["corte_id"] if vig else None
        self.evento("INICIO", f"origen={origen.relative_to(RAIZ) if origen.is_relative_to(RAIZ) else origen}; "
                              f"corte vigente={corte_vig}", corte=corte_vig)
        self.volcar()  # PC4: reserva el seq de inmediato para ejecuciones superpuestas
        op_id, huella = self._operacion(lote, origen)
        previa = self.q(f"SELECT DISTINCT huella FROM {{control}}.operaciones WHERE operacion_id = '{op_id}'",
                        "operacion_previa")
        if any(r["huella"] != huella for r in previa):
            self.evento("OPERACION_RECHAZADA", f"El ID de operación {op_id} ya se usó con otra huella; "
                                               f"se conserva {corte_vig}", corte=corte_vig)
            self._registrar_operacion(op_id, huella, corte_vig, None, "OPERACION_RECHAZADA",
                                      "ID de operación reutilizado con otra huella")
            self.volcar()
            return {"estado": "OPERACION_RECHAZADA", "corte": corte_vig, "intento": self.ctx["intento"], "seq": seq}
        try:
            r = self._lote(lote, origen, detener_tras, vig)
            pub = r.get("corte") if r.get("estado") in ("PUBLICADO", "RECUPERADO") else None
            self._registrar_operacion(op_id, huella, corte_vig, pub, r.get("estado"), r.get("motivo", ""))
            return r
        except Interrupcion as e:
            self.evento("INTERRUMPIDO", str(e), corte=corte_vig)
            self._registrar_operacion(op_id, huella, corte_vig, None, "INTERRUMPIDO", str(e))
            return {"estado": "INTERRUMPIDO", "corte": corte_vig, "intento": self.ctx["intento"], "seq": seq}
        finally:
            self.volcar()

    def _operacion(self, lote, origen):
        self.q("CREATE TABLE IF NOT EXISTS {control}.operaciones (espacio STRING, operacion_id STRING, "
               "huella STRING, lote_id STRING, seq INT64, intento_id STRING, corte_base STRING, "
               "corte_candidato STRING, corte_publicado STRING, estado STRING, causa STRING, "
               "inicio TIMESTAMP, fin TIMESTAMP)", "ddl_operaciones")
        partes = []
        for fuente, fcfg in self.cfg["fuentes"].items():
            ruta = origen / fcfg["archivo"]
            if ruta.exists():
                partes.append(f"{fuente}:{hashlib.md5(ruta.read_bytes()).hexdigest()}")
        self.ctx["inicio"], self.ctx["candidato"] = ahora(), None
        return os.environ.get("OPERACION") or f"{self.nombre}:{lote}", hashlib.md5("|".join(partes).encode()).hexdigest()

    def _registrar_operacion(self, op_id, huella, corte_base, corte_pub, estado, causa):
        fila = {"espacio": self.nombre, "operacion_id": op_id, "huella": huella, "lote_id": self.ctx["lote"],
                "seq": self.ctx["seq"], "intento_id": self.ctx["intento"], "corte_base": corte_base,
                "corte_candidato": self.ctx.get("candidato"), "corte_publicado": corte_pub, "estado": estado,
                "causa": causa, "inicio": self.ctx.get("inicio"), "fin": ahora()}
        self.cargar(f"{self.ds['control']}.operaciones", [fila], "operacion")
        self._csv("operaciones.csv", fila)

    def _lote(self, lote, origen, detener_tras, vig):
        seq, intento = self.ctx["seq"], self.ctx["intento"]
        corte_vig = vig["corte_id"] if vig else None
        archivos = []
        for fuente, fcfg in self.cfg["fuentes"].items():
            ruta = origen / fcfg["archivo"]
            if ruta.exists():
                archivos.append((fuente, fcfg, ruta))
        if not archivos:
            raise SystemExit(f"No hay archivos en {origen}")
        rechazos, filas_datos = [], {}
        # Primero se validan todos los contratos: si un archivo falla, ningún archivo del intento se procesa.
        revisados = []
        for fuente, fcfg, ruta in archivos:
            contrato = json.loads((RAIZ / fcfg["contrato"]).read_text(encoding="utf-8"))
            datos = ruta.read_bytes()
            lineas = [l for l in datos.decode("utf-8").splitlines() if l.strip()]
            ok, motivo = self.validar_contrato(contrato, lineas)
            revisados.append((fuente, ruta, contrato, datos, lineas, ok, motivo))
        lote_ok = all(x[5] for x in revisados)
        for fuente, ruta, contrato, datos, lineas, ok, motivo in revisados:
            ts = ahora()
            # Se conserva siempre el archivo recibido; contrato_ok marca si el intento puede procesarse.
            self.cargar(f"{self.ds['raw']}.{fuente}_lineas", [
                {"espacio": self.nombre, "fuente": fuente, "seq": seq, "lote_id": lote, "intento_id": intento,
                 "archivo": ruta.name, "md5_archivo": hashlib.md5(datos).hexdigest(), "nro_linea": i,
                 "linea": l, "contrato_ok": lote_ok, "ts_ingesta": ts} for i, l in enumerate(lineas, start=1)],
                f"raw_{fuente}")
            relect = self.q(f"SELECT linea FROM {{raw}}.{fuente}_lineas WHERE seq = {seq} ORDER BY nro_linea",
                            f"relectura_{fuente}")
            md5_orig = hashlib.md5(("\n".join(lineas) + "\n").encode()).hexdigest()
            md5_rel = hashlib.md5(("\n".join(r["linea"] for r in relect) + "\n").encode()).hexdigest()
            n = len(lineas) - (1 if contrato["formato"] == "csv" else 0)
            filas_datos[fuente] = n
            self.cargar(f"{self.ds['control']}.lote_archivo", [{
                "espacio": self.nombre, "seq": seq, "lote_id": lote, "intento_id": intento, "fuente": fuente,
                "archivo": ruta.name, "md5": hashlib.md5(datos).hexdigest(), "md5_relectura": md5_rel,
                "bytes": len(datos), "filas_datos": n,
                "contrato": f"{contrato['fuente']} v{contrato['version_contrato']}", "contrato_ok": ok,
                "motivo": motivo, "ts": ts}], f"lote_archivo_{fuente}")
            self.evento("RELECTURA_MD5_OK" if md5_rel == md5_orig else "RELECTURA_MD5_FALLA",
                        f"{ruta.name}: {n} filas; md5 normalizado {md5_orig}", fuente=fuente)
            self.evento("ESQUEMA_OK" if ok else "ESQUEMA_RECHAZADO", f"{ruta.name}: {motivo}", fuente=fuente)
            self._control_fila("ESQUEMA", f"Contrato {contrato['fuente']} v{contrato['version_contrato']}: "
                                          "campos obligatorios, orden y formato",
                               "100 % de campos obligatorios", motivo, "OK" if ok else "FALLA", "BLOQUEANTE",
                               "Rechazar el archivo completo y conservar el corte vigente", corte_vig)
            if not ok:
                rechazos.append(f"{ruta.name}: {motivo}")
        if rechazos:
            self.evento("RECHAZADO", "; ".join(rechazos) + f". Se conserva el corte vigente {corte_vig}",
                        corte=corte_vig)
            return {"estado": "RECHAZADO_ESQUEMA", "corte": corte_vig, "intento": intento, "seq": seq,
                    "motivo": "; ".join(rechazos)}

        for s in sentencias(self.leer_sql(f"{self.tipo}/20_trusted.sql")):
            self.q(s, "trusted", {"seq_base": int(vig["seq"]) if vig else 0})
        self.evento("TRUSTED_OK", "Capa trusted reconstruida y cuarentena actualizada")

        conc = {}
        for fuente, _, _ in archivos:
            filas = self.q(self.sql_conciliacion(fuente), f"conciliacion_{fuente}")
            ts = ahora()
            self.cargar(f"{self.ds['control']}.conciliacion", [
                {"espacio": self.nombre, "seq": seq, "lote_id": lote, "intento_id": intento, "fuente": fuente,
                 "resultado": r["resultado"], "detalle": r["detalle"], "filas": int(r["filas"]), "ts": ts}
                for r in filas], f"conciliacion_{fuente}")
            for r in filas:
                self._csv("conciliacion.csv", {"seq": seq, "intento": intento, "fuente": fuente, **r})
            tot = {}
            for r in filas:
                tot[r["resultado"]] = tot.get(r["resultado"], 0) + int(r["filas"])
            conc[fuente] = tot
            cuadra = sum(tot.values()) == filas_datos[fuente]
            self.evento("CONCILIACION_OK" if cuadra else "CONCILIACION_FALLA",
                        f"entrada {filas_datos[fuente]} = " + " + ".join(f"{k} {v}" for k, v in sorted(tot.items())),
                        fuente=fuente)

        h = self.hash_estado()
        if vig and vig["estado_hash"] == h:
            conf = self.q("SELECT COUNT(*) AS n FROM {curated}.cortes_publicados WHERE corte_id = "
                          "(SELECT corte_id FROM {curated}.corte_publicado)", "confirmacion")[0]["n"]
            if int(conf) == 0:
                self.q("CREATE OR REPLACE TABLE {curated}.cortes_publicados AS SELECT * FROM {curated}.cortes_publicados "
                       "WHERE corte_id <> (SELECT corte_id FROM {curated}.corte_publicado) "
                       "UNION ALL SELECT * FROM {curated}.corte_publicado", "recuperar_confirmacion")
                self.evento("CONFIRMACION_RECUPERADA", f"El corte {corte_vig} ya estaba visible; se completa su "
                                                       "registro sin nueva publicación", corte=corte_vig)
                return {"estado": "RECUPERADO", "corte": corte_vig, "intento": intento, "seq": seq,
                        "conciliacion": conc}
            self.evento("SIN_CAMBIOS", f"El estado de negocio no cambió; se conserva el corte {corte_vig}",
                        corte=corte_vig)
            return {"estado": "SIN_CAMBIOS", "corte": corte_vig, "intento": intento, "seq": seq,
                    "conciliacion": conc}

        n = int(self.q("SELECT COUNT(*) AS n FROM {curated}.cortes_publicados", "conteo_cortes")[0]["n"])
        corte = f"C{n}_{lote}"
        self.ctx["candidato"] = corte
        self.evento("CANDIDATO", f"Se preparan objetos candidatos del corte {corte}", corte=corte)
        for paso, texto in pasos(self.leer_sql(f"{self.tipo}/40_curated.sql")):
            for s in sentencias(texto):
                self.q(s, paso, {"corte": corte})
            self.evento("PASO_OK", paso, corte=corte)
            if detener_tras == paso:
                raise Interrupcion(f"Flujo detenido a propósito tras '{paso}' (simulación P8). "
                                   f"El puntero sigue en {corte_vig}; el candidato {corte} no es visible.")

        ctrl = self.q(self.leer_sql(f"{self.tipo}/50_controles.sql"), "controles", {"corte": corte})
        for c in ctrl:
            self._control_fila(c["control"], c["regla"], c["umbral"], c["observado"], c["estado"],
                               c["severidad"], c["accion"], corte, cargar=False)
        self._volcar_controles()
        bloqueos = [c for c in ctrl if c["estado"] == "FALLA" and c["severidad"] == "BLOQUEANTE"]
        if bloqueos:
            self.evento("NO_PUBLICADO", "; ".join(f"{c['control']}: {c['regla']} ({c['observado']})"
                                                  for c in bloqueos) + f". Se conserva {corte_vig}",
                        corte=corte_vig)
            return {"estado": "NO_PUBLICADO", "corte": corte_vig, "intento": intento, "seq": seq}
        self.evento("CONTROLES_OK", f"{len(ctrl)} controles sin bloqueos", corte=corte)

        orden_lotes = list(self.cfg["lotes"].keys())
        incluidos = set(vig["lotes"].split(",")) if vig else set()
        incluidos.add(lote)
        lotes_txt = ",".join(sorted(incluidos, key=orden_lotes.index))
        ts = ahora().strftime("%Y-%m-%d %H:%M:%S+00")
        if os.environ.get("PAUSA_PUBLICAR"):
            self.evento("CANDIDATO_LISTO", f"Candidato {corte} validado sobre la base {corte_vig}; en espera", corte=corte)
            self.volcar()
            input(f"  [{self.nombre} {intento}] Candidato {corte} listo sobre {corte_vig}. Enter para publicar... ")
        ruta_pub = f"{self.tipo}/70_publicar.sql" if (RAIZ / "sql" / self.tipo / "70_publicar.sql").exists() \
            else "comun/70_publicar.sql"
        for i, s in enumerate(sentencias(self.leer_sql(ruta_pub))):
            try:
                self.q(s, "publicar", {"corte": corte, "ts": ts, "lotes": lotes_txt, "hash": h, "base": corte_vig or ""})
            except RuntimeError as e:
                if "BASE_OBSOLETA" not in str(e):
                    raise
                self.evento("BASE_OBSOLETA", f"El candidato {corte} se preparó sobre {corte_vig}, pero el corte "
                                             "visible cambió; no se publica", corte=corte_vig)
                self.evento("NO_PUBLICADO", f"Candidato {corte} descartado por base obsoleta; reprocesar sobre el "
                                            "corte vigente", corte=corte_vig)
                return {"estado": "BASE_OBSOLETA", "corte": corte_vig, "intento": intento, "seq": seq,
                        "candidato": corte}
            if i == 0 and detener_tras == "publicado":
                raise Interrupcion(f"Interrupción simulada tras hacer visible {corte} y antes de confirmar el éxito")
        self.evento("PUBLICADO", f"Corte {corte} publicado con lotes {lotes_txt}", corte=corte)
        return {"estado": "PUBLICADO", "corte": corte, "intento": intento, "seq": seq, "conciliacion": conc}

    _ctrl_pend = None

    def _control_fila(self, control, regla, umbral, observado, estado, severidad, accion, corte, cargar=True):
        fila = {"espacio": self.nombre, "seq": self.ctx["seq"], "lote_id": self.ctx["lote"],
                "intento_id": self.ctx["intento"], "corte_id": corte, "control": control, "regla": regla,
                "umbral": umbral, "observado": str(observado), "estado": estado, "severidad": severidad,
                "accion": accion, "ts": ahora()}
        self._csv("controles.csv", fila)
        if self._ctrl_pend is None:
            self._ctrl_pend = []
        self._ctrl_pend.append(fila)
        if cargar:
            self._volcar_controles()

    def _volcar_controles(self):
        if self._ctrl_pend:
            pend, self._ctrl_pend = self._ctrl_pend, []
            self.cargar(f"{self.ds['control']}.resultado_control", pend, "controles")

    # ---------- consultas y limpieza ----------
    def consultar(self, sql, nombre_csv=None, paso="consulta", cache=True):
        filas = self.q(sql, paso, cache=cache)
        if nombre_csv:
            ruta = self.dir_ev / "consultas" / nombre_csv
            ruta.parent.mkdir(exist_ok=True)
            with open(ruta, "w", newline="", encoding="utf-8") as f:
                if filas:
                    w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
                    w.writeheader()
                    for r in filas:
                        w.writerow({k: serializar(v) for k, v in r.items()})
        return filas

    def limpiar(self):
        for c in CAPAS:
            self.motor.borrar_dataset(self.ds[c])
        print(f"Datasets de {self.nombre} eliminados")


def crear_motor(args):
    if args.motor == "bigquery":
        if not args.proyecto:
            raise SystemExit("Falta --proyecto (ID del proyecto de Google Cloud)")
        return MotorBigQuery(args.proyecto, cargar_config().get("ubicacion_bigquery", "US"))
    ruta = Path(args.duckdb)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    return MotorDuckDB(ruta)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--motor", choices=["bigquery", "duckdb"], default="bigquery")
    ap.add_argument("--proyecto", help="ID del proyecto de Google Cloud (motor bigquery)")
    ap.add_argument("--duckdb", default=str(RAIZ / "evidencias" / "duckdb" / "contraste_local.duckdb"))
    ap.add_argument("--evidencias", default=str(RAIZ / "evidencias"))
    ap.add_argument("--sufijo", help="Etiqueta de ejecución (p. ej. r2) para crear datasets nuevos sin borrar los anteriores")
    ap.add_argument("--pausa-p8", action="store_true",
                    help="En 'escenario', se detiene durante la interrupción de P8 para capturar el tablero")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init"); s.add_argument("--espacio", required=True)
    s = sub.add_parser("lote"); s.add_argument("--espacio", required=True); s.add_argument("--lote", required=True)
    s.add_argument("--origen", help="Carpeta con los archivos del lote (por defecto datos/<espacio>/<lote>)")
    s.add_argument("--detener-tras", help="Simula una interrupción después de este paso de curated (P8)")
    s = sub.add_parser("escenario"); s.add_argument("--espacio", required=True)
    s = sub.add_parser("consulta"); s.add_argument("--espacio", required=True); s.add_argument("--sql", required=True)
    s.add_argument("--csv")
    s = sub.add_parser("finops"); s.add_argument("--espacio", default="propio")
    s = sub.add_parser("permisos"); s.add_argument("--espacio", required=True); s.add_argument("--bi-email", required=True)
    s = sub.add_parser("probar-acceso"); s.add_argument("--espacio", default="propio")
    s.add_argument("--proyecto-datos", help="Proyecto donde están los datasets (si el usuario BI usa otro)")
    s = sub.add_parser("limpiar"); s.add_argument("--espacio", required=True)
    s.add_argument("--confirmo", action="store_true")
    args = ap.parse_args()

    motor = crear_motor(args)
    esp = Espacio(motor, args.espacio, args.evidencias, args.sufijo, args.pausa_p8)
    if args.cmd == "init":
        esp.init()
    elif args.cmd == "lote":
        r = esp.lote(args.lote, args.origen, args.detener_tras)
        print(json.dumps(r, ensure_ascii=False, default=str, indent=2))
    elif args.cmd == "escenario":
        import escenarios
        escenarios.ejecutar(esp)
    elif args.cmd == "consulta":
        sql = Path(args.sql).read_text(encoding="utf-8") if args.sql.endswith(".sql") else args.sql
        for r in esp.consultar(sql, args.csv):
            print({k: serializar(v) for k, v in r.items()})
    elif args.cmd == "finops":
        import operacion
        operacion.finops(esp)
    elif args.cmd == "permisos":
        import operacion
        operacion.permisos(esp, args.bi_email)
    elif args.cmd == "probar-acceso":
        import operacion
        operacion.probar_acceso(esp, args.proyecto_datos)
    elif args.cmd == "limpiar":
        if not args.confirmo:
            raise SystemExit("Agrega --confirmo para borrar los datasets del espacio")
        esp.limpiar()
    if args.cmd not in ("limpiar", "probar-acceso"):
        esp.volcar()


if __name__ == "__main__":
    main()
