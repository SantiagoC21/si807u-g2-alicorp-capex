"""Motores de ejecución del orquestador.

- MotorBigQuery: ejecución en la nube (Google BigQuery). Es el único motor válido como evidencia.
- MotorDuckDB: contraste local. Traduce el mismo SQL (dialecto BigQuery) con sqlglot. Sus resultados
  NO son evidencia en la nube; solo sirven para depurar y como contraste.
"""
import datetime as dt
import decimal
import re
import time
import uuid


def serializar(v):
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat()
    if isinstance(v, decimal.Decimal):
        return str(v)
    return v


class MotorBigQuery:
    nombre = "bigquery"

    def __init__(self, proyecto, ubicacion="US"):
        from google.cloud import bigquery  # se instala con requirements.txt
        self.bq = bigquery
        self.proyecto = proyecto
        self.ubicacion = ubicacion
        self.cli = bigquery.Client(project=proyecto, location=ubicacion)

    def ejecutar(self, sql, paso, cache=True, etiquetas=None, dry_run=False):
        cfg = self.bq.QueryJobConfig(use_query_cache=cache, labels=etiquetas or {}, dry_run=dry_run)
        prefijo = re.sub(r"[^a-zA-Z0-9_-]", "_", f"pc3_{paso}_")
        t0 = time.time()
        job = self.cli.query(sql, job_config=cfg, job_id_prefix=prefijo)
        if dry_run:
            return [], {"job_id": job.job_id, "bytes_procesados": job.total_bytes_processed,
                        "bytes_facturados": None, "duracion_ms": 0, "cache": False}
        filas = [dict(r.items()) for r in job.result()]
        dur = (job.ended - job.started).total_seconds() * 1000 if job.ended and job.started else (time.time() - t0) * 1000
        return filas, {"job_id": job.job_id, "bytes_procesados": job.total_bytes_processed,
                       "bytes_facturados": job.total_bytes_billed, "duracion_ms": int(dur),
                       "cache": bool(job.cache_hit)}

    def cargar(self, tabla, filas, paso="carga"):
        if not filas:
            return None
        ref = f"{self.proyecto}.{tabla}"
        esquema = self.cli.get_table(ref).schema
        cfg = self.bq.LoadJobConfig(schema=esquema, write_disposition="WRITE_APPEND",
                                    source_format="NEWLINE_DELIMITED_JSON")
        prefijo = re.sub(r"[^a-zA-Z0-9_-]", "_", f"pc3_{paso}_")
        t0 = time.time()
        job = self.cli.load_table_from_json([{k: serializar(v) for k, v in f.items()} for f in filas],
                                            ref, job_config=cfg, job_id_prefix=prefijo)
        job.result()
        return {"job_id": job.job_id, "bytes_procesados": None, "bytes_facturados": None,
                "duracion_ms": int((time.time() - t0) * 1000), "cache": False}

    def crear_dataset(self, nombre):
        ds = self.bq.Dataset(f"{self.proyecto}.{nombre}")
        ds.location = self.ubicacion
        self.cli.create_dataset(ds, exists_ok=True)

    def borrar_dataset(self, nombre):
        self.cli.delete_dataset(f"{self.proyecto}.{nombre}", delete_contents=True, not_found_ok=True)


class MotorDuckDB:
    nombre = "duckdb"

    def __init__(self, ruta):
        import duckdb
        import sqlglot
        self.sqlglot = sqlglot
        self.con = duckdb.connect(str(ruta))
        self.con.execute("CREATE OR REPLACE MACRO farm_fingerprint(x) AS "
                         "CAST(hash(x) % 9223372036854775807 AS BIGINT)")
        self.proyecto = "local"

    def traducir(self, sql):
        return self.sqlglot.transpile(sql, read="bigquery", write="duckdb")[0]

    def ejecutar(self, sql, paso, cache=True, etiquetas=None, dry_run=False):
        t0 = time.time()
        cur = self.con.execute(self.traducir(sql))
        filas = []
        if cur.description:
            cols = [d[0] for d in cur.description]
            filas = [dict(zip(cols, r)) for r in cur.fetchall()]
        return filas, {"job_id": f"duckdb-{paso}-{uuid.uuid4().hex[:8]}", "bytes_procesados": None,
                       "bytes_facturados": None, "duracion_ms": int((time.time() - t0) * 1000), "cache": False}

    def cargar(self, tabla, filas, paso="carga"):
        if not filas:
            return None
        t0 = time.time()
        cols = list(filas[0].keys())
        self.con.executemany(f"INSERT INTO {tabla} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                             [[f[c] for c in cols] for f in filas])
        return {"job_id": f"duckdb-{paso}-{uuid.uuid4().hex[:8]}", "bytes_procesados": None,
                "bytes_facturados": None, "duracion_ms": int((time.time() - t0) * 1000), "cache": False}

    def crear_dataset(self, nombre):
        self.con.execute(f"CREATE SCHEMA IF NOT EXISTS {nombre}")

    def borrar_dataset(self, nombre):
        self.con.execute(f"DROP SCHEMA IF EXISTS {nombre} CASCADE")
