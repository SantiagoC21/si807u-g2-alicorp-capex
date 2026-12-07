#!/usr/bin/env python3
"""Examen final G2 · Orquestador de inferencia, validación y publicación (F4, F5, F7, F9)."""
import argparse
import hashlib
import datetime as dt
import getpass
import sys
import uuid

from google.api_core.exceptions import NotFound
from google.cloud import bigquery

PROYECTO = "ine-alicorp"
ENTORNOS = {
    "prod": {"out": "g2_final_ml", "ctl": "g2_final_control"},
    "prueba": {"out": "g2_final_prueba", "ctl": "g2_final_prueba"},
}
ML, HIST = "g2_final_ml", "g2_final_hist"
M1, M2 = "m1_lin_v1", "m2_bt_v1"
DATASET_ID = "DS-G2-FINAL-v1"
UMBRAL_AMPLIO, UMBRAL_ALTO = 0.20, 0.50
COBERTURA_MIN = 0.99
UMB_DERIVA, UMB_FRESCURA, UMB_ALTO_MIN, UMB_ALTO_MAX = 0.25, 45, 0.30, 0.65
RESPONSABLE = "Analista de control CAPEX"
ACCIONES = {
    "deriva_neto_m12": "Suspender el uso de M1/M2 para el corte, revisar la fuente y reentrenar si la deriva persiste",
    "frescura_dias": "Publicar el corte pendiente o marcar las predicciones como desactualizadas en el tablero",
    "prop_alto": "Revisar la calibración de M2 antes de usar el nivel ALTO",
}
FEAT = ("CAST(mes_del_anio AS STRING) AS mes_cat, neto_l0, neto_l1, neto_l2, neto_m3, neto_m6, neto_m12, neto_sd12, "
        "ratio_pb_3m, subejec_l0, subejec_3m, aj_6m, tard_6m, pb_objetivo, neto_l12, frente, sociedad, moneda, grupo_clasificacion")

S = bigquery.SchemaField
ESQUEMAS = {
    "corridas": [S("corrida_id", "STRING"), S("operacion_id", "STRING"), S("huella_entrada", "STRING"), S("tipo", "STRING"),
                 S("entorno", "STRING"), S("corte_entrada", "STRING"), S("modelo_m1", "STRING"), S("modelo_m2", "STRING"),
                 S("dataset_id", "STRING"), S("estado", "STRING"), S("causa", "STRING"), S("ts", "TIMESTAMP"), S("usuario", "STRING")],
    "validaciones": [S("corrida_id", "STRING"), S("control", "STRING"), S("observado", "FLOAT"), S("esperado", "STRING"),
                     S("resultado", "STRING"), S("ts", "TIMESTAMP")],
    "jobs": [S("corrida_id", "STRING"), S("etapa", "STRING"), S("job_id", "STRING"), S("bytes_facturados", "INTEGER"),
             S("estado", "STRING"), S("ts", "TIMESTAMP")],
    "monitoreo": [S("corrida_id", "STRING"), S("corte_entrada", "STRING"), S("fecha_operacion", "DATE"), S("indicador", "STRING"),
                  S("valor", "FLOAT"), S("umbral", "STRING"), S("supera", "BOOLEAN"), S("ts", "TIMESTAMP")],
    "alertas": [S("alerta_id", "STRING"), S("corrida_id", "STRING"), S("indicador", "STRING"), S("valor", "FLOAT"),
                S("umbral", "STRING"), S("responsable", "STRING"), S("accion", "STRING"), S("estado", "STRING"), S("ts", "TIMESTAMP")],
    "pred_historial_pub": [S("corrida_id", "STRING"), S("operacion_id", "STRING"), S("corte_entrada", "STRING"),
                           S("base", "STRING"), S("tipo", "STRING"), S("ts", "TIMESTAMP")],
}


class Pipeline:
    def __init__(self, a):
        self.a = a
        self.bq = bigquery.Client(project=PROYECTO)
        self.out = f"{PROYECTO}.{ENTORNOS[a.entorno]['out']}"
        self.ctl = f"{PROYECTO}.{ENTORNOS[a.entorno]['ctl']}"
        ahora = dt.datetime.now(dt.timezone.utc)
        self.corrida = f"R{ahora:%Y%m%d%H%M%S}-{uuid.uuid4().hex[:6]}"
        self.op = f"INF:{a.corte}:{M1}+{M2}"
        self.huella, self.tipo, self.version = None, None, None
        self.usuario = getpass.getuser()

    @staticmethod
    def ts():
        return dt.datetime.now(dt.timezone.utc).isoformat()

    def p(self, **kw):
        ps = [bigquery.ScalarQueryParameter("corte", "STRING", self.a.corte)]
        for k, v in kw.items():
            ps.append(bigquery.ScalarQueryParameter(k, "DATE" if k == "fecha_op" else "STRING", v))
        return ps

    def registrar(self, tabla, filas):
        destino = f"{self.out if tabla == 'pred_historial_pub' else self.ctl}.{tabla}"
        cfg = bigquery.LoadJobConfig(schema=ESQUEMAS[tabla], write_disposition="WRITE_APPEND",
                                     create_disposition="CREATE_IF_NEEDED")
        self.bq.load_table_from_json(filas, destino, job_config=cfg).result()

    def q(self, sql, etapa, params=None, destino=None):
        cfg = bigquery.QueryJobConfig(query_parameters=params or [])
        if destino:
            cfg.destination = destino
            cfg.write_disposition = "WRITE_APPEND"
        job = self.bq.query(sql, job_config=cfg)
        try:
            filas = list(job.result())
        except Exception:
            self.registrar("jobs", [{"corrida_id": self.corrida, "etapa": etapa, "job_id": job.job_id,
                                     "bytes_facturados": 0, "estado": "ERROR", "ts": self.ts()}])
            raise
        self.registrar("jobs", [{"corrida_id": self.corrida, "etapa": etapa, "job_id": job.job_id,
                                 "bytes_facturados": job.total_bytes_billed or 0, "estado": "DONE", "ts": self.ts()}])
        return filas

    def evento(self, estado, causa=""):
        self.registrar("corridas", [{
            "corrida_id": self.corrida, "operacion_id": self.op, "huella_entrada": self.huella, "tipo": self.tipo,
            "entorno": self.a.entorno, "corte_entrada": self.a.corte, "modelo_m1": M1, "modelo_m2": M2,
            "dataset_id": DATASET_ID, "estado": estado, "causa": causa, "ts": self.ts(), "usuario": self.usuario}])
        print(f"[{self.corrida}] {estado} {causa}")

    def existe(self, tabla):
        try:
            self.bq.get_table(tabla)
            return True
        except NotFound:
            return False

    def publicada(self):
        t = f"{self.out}.pred_publicada"
        if not self.existe(t):
            return None
        return self.q(f"SELECT MAX(corrida_id) AS c FROM `{t}`", "lectura_puntero")[0].c

    def entrada(self, tabla, feat):
        sql = f"SELECT oi, corte_id, instante, mes_objetivo, {feat} FROM `{PROYECTO}.{ML}.{tabla}` WHERE corte_id = @corte"
        if self.a.simular == "incompleta":
            sql += " AND MOD(ABS(FARM_FINGERPRINT(oi)), 10) != 0"
        if self.a.simular == "deriva":
            cols = ["neto_l0", "neto_l1", "neto_l2", "neto_m3", "neto_m6", "neto_m12"]
            rep = ", ".join(f"{c} * NUMERIC '1.6' AS {c}" for c in cols)
            sql = f"SELECT * REPLACE ({rep}) FROM ({sql})"
        return sql

    def calcular_huella(self):
        v1 = self.bq.get_model(f"{PROYECTO}.{ML}.{M1}").created.isoformat()
        v2 = self.bq.get_model(f"{PROYECTO}.{ML}.{M2}").created.isoformat()
        self.version = f"{M1}@{v1}|{M2}@{v2}"
        sql = f"""SELECT TO_HEX(MD5(CONCAT(
            (SELECT STRING_AGG(TO_JSON_STRING(t), '' ORDER BY TO_JSON_STRING(t)) FROM ({self.entrada('ds_m1', 'h, ' + FEAT)}) t),
            (SELECT STRING_AGG(TO_JSON_STRING(t), '' ORDER BY TO_JSON_STRING(t)) FROM ({self.entrada('ds_m2', FEAT)}) t),
            @version))) AS huella"""
        self.huella = self.q(sql, "huella", self.p(version=self.version))[0].huella

    def clasificar(self):
        if self.a.forzar:
            self.tipo = "REEJECUCION_FORZADA"
            return None, None
        filas = []
        if self.existe(f"{self.ctl}.corridas"):
            filas = self.q(f"SELECT corrida_id, huella_entrada, estado FROM `{self.ctl}.corridas` "
                           f"WHERE operacion_id = @op ORDER BY ts", "reenvio", self.p(op=self.op))
        pub = self.publicada()
        publicadas = [f for f in filas if f.huella_entrada == self.huella and f.estado == "PUBLICADO"]
        if publicadas and pub == publicadas[-1].corrida_id:
            self.tipo = "REENVIO"
            return "SIN_CAMBIOS", publicadas[-1].corrida_id
        if any(f.huella_entrada == self.huella for f in filas):
            self.tipo = "REINTENTO"
        else:
            self.tipo = "NUEVA_CORRIDA" if not filas else "NUEVA_CORRIDA_CAMBIO"
        return None, None

    def inferir(self):
        sql = f"""
        SELECT @corrida AS corrida_id, @op AS operacion_id, 'M1' AS tarea, '{M1}' AS modelo, @version AS version_modelo,
               '{DATASET_ID}' AS dataset_id, corte_id AS corte_entrada, instante, oi, h, mes_objetivo, moneda, frente, sociedad,
               predicted_objetivo AS valor, CAST(NULL AS FLOAT64) AS prob, CAST(NULL AS STRING) AS nivel,
               CURRENT_TIMESTAMP() AS generado_en
        FROM ML.PREDICT(MODEL `{PROYECTO}.{ML}.{M1}`, ({self.entrada('ds_m1', 'h, ' + FEAT)}))
        UNION ALL
        SELECT @corrida, @op, 'M2', '{M2}', @version, '{DATASET_ID}', corte_id, instante, oi, 1, mes_objetivo, moneda, frente, sociedad,
               CAST(NULL AS FLOAT64), pr,
               CASE WHEN pr >= {UMBRAL_ALTO} THEN 'ALTO' WHEN pr >= {UMBRAL_AMPLIO} THEN 'MEDIO' ELSE 'BAJO' END,
               CURRENT_TIMESTAMP()
        FROM (SELECT *, (SELECT prob FROM UNNEST(predicted_etiqueta_probs) WHERE label = 1) AS pr
              FROM ML.PREDICT(MODEL `{PROYECTO}.{ML}.{M2}`, ({self.entrada('ds_m2', FEAT)})))"""
        self.q(sql, "inferencia", self.p(corrida=self.corrida, op=self.op, version=self.version),
               destino=f"{self.out}.pred_salidas")

    def monitorear(self):
        sql = f"""
        WITH e AS ({self.entrada('ds_m1', 'h, ' + FEAT)}),
        ref AS (SELECT AVG(neto_m12) AS m FROM `{PROYECTO}.{ML}.ds_m1` WHERE particion = 'entrenamiento'),
        s AS (SELECT * FROM `{self.out}.pred_salidas` WHERE corrida_id = @corrida),
        f AS (SELECT IFNULL(@fecha_op, DATE_ADD((SELECT MAX(instante) FROM s), INTERVAL 5 DAY)) AS fecha_op)
        SELECT ABS(SAFE_DIVIDE((SELECT AVG(neto_m12) FROM e WHERE h = 1), (SELECT m FROM ref)) - 1) AS deriva,
               DATE_DIFF((SELECT fecha_op FROM f), (SELECT MAX(instante) FROM s), DAY) AS frescura,
               SAFE_DIVIDE((SELECT COUNTIF(nivel = 'ALTO') FROM s), (SELECT COUNTIF(tarea = 'M2') FROM s)) AS prop_alto,
               (SELECT fecha_op FROM f) AS fecha_op"""
        r = self.q(sql, "monitoreo", self.p(corrida=self.corrida, fecha_op=self.a.fecha_operacion))[0]
        ind = [("deriva_neto_m12", r.deriva or 0, f"<= {UMB_DERIVA}", (r.deriva or 0) > UMB_DERIVA),
               ("frescura_dias", r.frescura or 0, f"<= {UMB_FRESCURA}", (r.frescura or 0) > UMB_FRESCURA),
               ("prop_alto", r.prop_alto or 0, f"[{UMB_ALTO_MIN}, {UMB_ALTO_MAX}]",
                not (UMB_ALTO_MIN <= (r.prop_alto or 0) <= UMB_ALTO_MAX))]
        self.registrar("monitoreo", [{"corrida_id": self.corrida, "corte_entrada": self.a.corte,
                                      "fecha_operacion": r.fecha_op.isoformat(), "indicador": n, "valor": float(v),
                                      "umbral": u, "supera": s, "ts": self.ts()} for n, v, u, s in ind])
        alertas = [{"alerta_id": f"A-{self.corrida}-{n}", "corrida_id": self.corrida, "indicador": n, "valor": float(v),
                    "umbral": u, "responsable": RESPONSABLE, "accion": ACCIONES[n], "estado": "ABIERTA", "ts": self.ts()}
                   for n, v, u, s in ind if s]
        if alertas:
            self.registrar("alertas", alertas)
            self.evento("ALERTA", ", ".join(x["indicador"] for x in alertas))

    def validar(self):
        sql = f"""
        WITH s AS (SELECT * FROM `{self.out}.pred_salidas` WHERE corrida_id = @corrida)
        SELECT (SELECT COUNT(*) - COUNT(DISTINCT CONCAT(tarea, '|', oi, '|', CAST(h AS STRING))) FROM s) AS duplicados,
               SAFE_DIVIDE((SELECT COUNTIF(tarea = 'M1') FROM s),
                           (SELECT COUNT(*) FROM `{PROYECTO}.{ML}.ds_m1` WHERE corte_id = @corte)) AS cob_m1,
               SAFE_DIVIDE((SELECT COUNTIF(tarea = 'M2') FROM s),
                           (SELECT COUNT(*) FROM `{PROYECTO}.{ML}.ds_m2` WHERE corte_id = @corte)) AS cob_m2,
               (SELECT COUNTIF((tarea = 'M1' AND (valor IS NULL OR IS_NAN(valor)))
                            OR (tarea = 'M2' AND (prob IS NULL OR prob < 0 OR prob > 1))) FROM s) AS fuera_rango,
               (SELECT COUNTIF(corte_entrada != @corte) FROM s) AS corte_distinto,
               (SELECT MAX(corte_id) FROM `{PROYECTO}.{HIST}.cortes`) AS ultimo_corte,
               (SELECT COUNT(*) FROM `{self.out}.INFORMATION_SCHEMA.COLUMNS` WHERE table_name = 'pred_salidas') AS n_col"""
        r = self.q(sql, "validacion", self.p(corrida=self.corrida))[0]
        corte_ok = r.corte_distinto == 0 and r.ultimo_corte == self.a.corte
        ctl = [("ESQUEMA", r.n_col, "= 18 columnas", r.n_col == 18),
               ("UNICIDAD", r.duplicados, "= 0", r.duplicados == 0),
               ("COBERTURA_M1", r.cob_m1 or 0, f">= {COBERTURA_MIN}", (r.cob_m1 or 0) >= COBERTURA_MIN),
               ("COBERTURA_M2", r.cob_m2 or 0, f">= {COBERTURA_MIN}", (r.cob_m2 or 0) >= COBERTURA_MIN),
               ("RANGO", r.fuera_rango, "= 0", r.fuera_rango == 0),
               ("CORTE", 0 if corte_ok else 1, f"corte = {r.ultimo_corte}", corte_ok)]
        self.registrar("validaciones", [{"corrida_id": self.corrida, "control": n, "observado": float(o), "esperado": e,
                                         "resultado": "OK" if ok else "FALLA", "ts": self.ts()} for n, o, e, ok in ctl])
        return [n for n, _, _, ok in ctl if not ok]

    def publicar(self, base, tipo="PUBLICACION", corrida=None):
        corrida = corrida or self.corrida
        t = f"`{self.out}.pred_publicada`"
        self.q(f"CREATE TABLE IF NOT EXISTS {t} (corrida_id STRING, operacion_id STRING, corte_entrada STRING, "
               f"publicado_en TIMESTAMP)", "publicacion")
        self.q(f"""CREATE OR REPLACE TABLE {t} AS
                   SELECT IF(IFNULL((SELECT MAX(corrida_id) FROM {t}), 'NINGUNA') = '{base or 'NINGUNA'}',
                             '{corrida}', ERROR('BASE_OBSOLETA')) AS corrida_id,
                          '{self.op}' AS operacion_id, '{self.a.corte}' AS corte_entrada, CURRENT_TIMESTAMP() AS publicado_en""",
               "publicacion")
        self.registrar("pred_historial_pub", [{"corrida_id": corrida, "operacion_id": self.op, "corte_entrada": self.a.corte,
                                               "base": base or "NINGUNA", "tipo": tipo, "ts": self.ts()}])

    def preparar(self):
        self.tipo = "PREPARACION"
        self.evento("INICIO", "preparación: vista histórica y conjuntos M1/M2 (sql/final/20_vista_historica.sql)")
        self.q(open("sql/final/20_vista_historica.sql", encoding="utf-8").read(), "preparacion")
        h = self.q(f"SELECT STRING_AGG(CONCAT(tabla, '/', particion, ':', huella), ',' ORDER BY tabla, particion) AS h "
                   f"FROM `{PROYECTO}.{ML}.ds_manifiesto`", "preparacion_manifiesto")[0].h
        self.evento("PREPARADO", f"huella_manifiesto={hashlib.md5(h.encode()).hexdigest()}")

    def ejecutar(self):
        if self.a.preparar:
            self.preparar()
        self.calcular_huella()
        res, previa = self.clasificar()
        if res == "SIN_CAMBIOS":
            self.evento("SIN_CAMBIOS", f"misma huella ya publicada en {previa}; visible: {previa}")
            return 0
        base = self.publicada()
        self.evento("INICIO", f"tipo={self.tipo}; base={base}; simular={self.a.simular}")
        self.inferir()
        self.evento("CANDIDATA_LISTA")
        self.monitorear()
        fallas = self.validar()
        if fallas:
            self.evento("BLOQUEADO", f"fallan: {','.join(fallas)}; sigue visible: {self.publicada()}")
            return 2
        try:
            self.publicar(base)
        except Exception as ex:
            if "BASE_OBSOLETA" in str(ex):
                self.evento("BASE_OBSOLETA", f"la base {base} ya no es la visible")
                return 3
            raise
        self.evento("PUBLICADO", f"visible: {self.corrida} (antes: {base})")
        return 0

    def restaurar(self, objetivo):
        self.tipo, self.op = "RESTAURACION", f"RESTAURAR:{objetivo}"
        hist = f"{self.out}.pred_historial_pub"
        n = 0
        if self.existe(hist):
            n = self.q(f"SELECT COUNT(*) AS n FROM `{hist}` WHERE corrida_id = @obj", "restauracion", self.p(obj=objetivo))[0].n
        if n == 0:
            self.evento("RESTAURACION_RECHAZADA", f"{objetivo} nunca fue publicada")
            return 2
        base = self.publicada()
        self.evento("INICIO", f"restaurar {objetivo} sobre {base}")
        self.publicar(base, "RESTAURACION", corrida=objetivo)
        self.evento("RESTAURADO", f"visible: {objetivo} (antes: {base})")
        return 0


def main():
    ap = argparse.ArgumentParser(description="Examen final G2 · inferencia y publicación")
    ap.add_argument("--entorno", choices=list(ENTORNOS), default="prod")
    ap.add_argument("--corte", default="H202605")
    ap.add_argument("--simular", choices=["ninguna", "incompleta", "deriva"], default="ninguna")
    ap.add_argument("--fecha-operacion", type=dt.date.fromisoformat, default=None)
    ap.add_argument("--restaurar", metavar="CORRIDA_ID")
    ap.add_argument("--preparar", action="store_true", help="Ejecuta la preparación de datos dentro de la misma corrida")
    ap.add_argument("--forzar", action="store_true", help="Re-ejecución completa aunque la huella ya esté publicada")
    a = ap.parse_args()
    if a.entorno == "prod" and a.simular != "ninguna":
        sys.exit("Las simulaciones de fallo solo se ejecutan con --entorno prueba")
    pl = Pipeline(a)
    sys.exit(pl.restaurar(a.restaurar) if a.restaurar else pl.ejecutar())


if __name__ == "__main__":
    main()
