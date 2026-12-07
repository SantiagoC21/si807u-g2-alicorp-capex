#!/usr/bin/env python3
"""Examen final G2 · Perfiles de acceso sobre las salidas analíticas (F6)."""
from google.api_core.exceptions import NotFound
from google.cloud import bigquery

P = "ine-alicorp"
AUTORIZADO = "pedro.castillo.s@uni.pe"
RESTRINGIDO = "pedrosantiagocastillosilva@gmail.com"
BI, BIR = "g2_final_bi", "g2_final_bi_aperu"
FUENTES = ["g2_final_ml", "g2_final_hist", "g2_final_control", "g2_propio_curated", BI]
FILTRO = "sociedad LIKE 'Alicorp Per%'"

VISTAS = [
    f"""CREATE OR REPLACE VIEW `{P}.{BI}.v_totales_mes` AS
        SELECT tipo_valor, origen, mes, moneda, sociedad, ROUND(SUM(neto), 2) AS neto_total, COUNT(DISTINCT oi) AS oi
        FROM `{P}.{BI}.v_serie_obs_est` GROUP BY tipo_valor, origen, mes, moneda, sociedad""",
    f"CREATE OR REPLACE VIEW `{P}.{BIR}.v_pred_publicada` AS SELECT * FROM `{P}.{BI}.v_pred_publicada` WHERE {FILTRO}",
    f"CREATE OR REPLACE VIEW `{P}.{BIR}.v_serie_obs_est` AS SELECT * FROM `{P}.{BI}.v_serie_obs_est` WHERE {FILTRO}",
    f"CREATE OR REPLACE VIEW `{P}.{BIR}.v_totales_mes` AS SELECT * FROM `{P}.{BI}.v_totales_mes` WHERE {FILTRO}",
    f"CREATE OR REPLACE VIEW `{P}.{BIR}.v_pred_metadatos` AS SELECT * FROM `{P}.{BI}.v_pred_metadatos`",
    f"CREATE OR REPLACE VIEW `{P}.{BIR}.v_disponibilidad` AS SELECT * FROM `{P}.{BI}.v_disponibilidad`",
    f"CREATE OR REPLACE VIEW `{P}.{BIR}.v_decision_uso` AS SELECT * FROM `{P}.{BI}.v_decision_uso`",
]


def main():
    c = bigquery.Client(project=P)
    try:
        c.get_dataset(f"{P}.{BIR}")
    except NotFound:
        d = bigquery.Dataset(f"{P}.{BIR}")
        d.location, d.description = "US", "Examen final G2 · vistas del perfil restringido (Alicorp Perú)"
        c.create_dataset(d)
        print(f"Dataset creado: {BIR}")
    for sql in VISTAS:
        c.query(sql).result()
    print(f"Vistas creadas: {len(VISTAS)}")

    vistas = [(ds, t.table_id) for ds in (BI, BIR) for t in c.list_tables(f"{P}.{ds}") if t.table_type == "VIEW"]
    for fuente in FUENTES:
        d = c.get_dataset(f"{P}.{fuente}")
        entradas = list(d.access_entries)
        ya = {(e.entity_id.get("datasetId"), e.entity_id.get("tableId")) for e in entradas if e.entity_type == "view"}
        nuevas = [bigquery.AccessEntry(None, "view", {"projectId": P, "datasetId": ds, "tableId": t})
                  for ds, t in vistas if ds != fuente and (ds, t) not in ya]
        if nuevas:
            d.access_entries = entradas + nuevas
            c.update_dataset(d, ["access_entries"])
        print(f"{fuente}: {len(nuevas)} vistas autorizadas nuevas")

    for ds, usuario in ((BI, AUTORIZADO), (BIR, RESTRINGIDO)):
        d = c.get_dataset(f"{P}.{ds}")
        entradas = list(d.access_entries)
        if not any(e.entity_type == "userByEmail" and e.entity_id == usuario for e in entradas):
            d.access_entries = entradas + [bigquery.AccessEntry("READER", "userByEmail", usuario)]
            c.update_dataset(d, ["access_entries"])
        print(f"{ds}: READER para {usuario}")

    d = c.get_dataset(f"{P}.{BI}")
    assert not any(e.entity_type == "userByEmail" and e.entity_id == RESTRINGIDO for e in d.access_entries), \
        "El perfil restringido no debe tener acceso a g2_final_bi"
    print("Comprobado: el perfil restringido NO tiene acceso a g2_final_bi")


if __name__ == "__main__":
    main()
