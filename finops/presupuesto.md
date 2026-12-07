# Presupuesto mensual y FinOps (P7)

**Supuestos** (FinOps Foundation, s. f.): moneda USD; región BigQuery `US`; frecuencia de carga mensual (un cierre
por mes, más una revisión tardía); volumen por cierre ≈ 520 filas de F1 + 20 eventos de F2; consumo BI de
4 usuarios con 20 actualizaciones al mes. Precios en `precios.json` (consultados el 22-11-2026, por confirmar).

| Rubro | Cómo se estima | Estimado mensual | Observado (completar con P7_finops.csv) |
|---|---|---|---|
| Almacenamiento | Σ bytes de los datasets × USD/GiB-mes, menos 10 GiB gratuitos | 0,00 (decenas de MB) | `bytes_almacenados` |
| Procesamiento por lote | jobs por lote × 10 MB mínimos facturados por tabla referenciada | 0,00 (bajo 1 TiB gratuito) | Σ `bytes_facturados` de `control.jobs` |
| Consultas BI | actualizaciones × vistas × bytes facturados por consulta | 0,00 (bajo 1 TiB gratuito) | bytes de Q1 y Q2 |
| Licencias | Power BI Desktop | 0,00 | — |
| **Total** | | **0,00 dentro del nivel gratuito** | |

**Costo sin nivel gratuito (referencia de escala)**: si el mes facturara, por ejemplo, 5 GB procesados, el costo
sería 5 / 1 024 TiB × 6,25 USD ≈ 0,03 USD. Se reemplaza con los bytes observados.

**Consultas equivalentes (P7)**: `Q1_vista_sobre_hechos` lee la vista `bi.v_kpi_mensual` (calcula desde los tres
hechos); `Q2_tabla_agregada` lee `curated.agg_kpi_mensual` (la misma vista materializada). Ambas con caché
desactivada; se comparan bytes procesados, bytes facturados y duración, y se verifica que la firma del resultado
sea idéntica. Nota: con tablas pequeñas ambas pueden facturar el mínimo de 10 MB; la diferencia se ve en bytes
procesados.
