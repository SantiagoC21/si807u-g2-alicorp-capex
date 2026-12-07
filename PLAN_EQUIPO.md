# Plan rápido del Grupo 2 · PC3 (entrega lunes 23-11-2026, 16:00)

Los roles son una propuesta; lo importante es que cada bloque tenga un responsable.

| Bloque | Responsable sugerido | Qué entrega | Puntos de rúbrica que cubre |
|---|---|---|---|
| Nube y ejecución | Mario (cuenta administradora) | Proyecto BigQuery sandbox, `ejecutar_todo.sh` corrido con `--pausa-p8` y grabado, permisos BI, `evidencias/bigquery/` | 3.1–3.5, 5.2, 5.3, 6.1 |
| Tablero y rol BI | Pedro (cuenta BI) | Power BI conectado a `g2_propio_bi` y `g2_anexoe_bi`; páginas ejecutiva, diagnóstica y Anexo E; capturas P8 (C2 y C3); valores de P6; `probar-acceso` en su Cloud Shell | 4.2, 4.3, 5.2 |
| Informe y anexos | Alexis | PDF: introducción, cap. 1 (negocio), cap. 2 (fuentes, modelo, KPIs, tablero), cap. 3 (arquitectura, controles, accesos y costos), conclusiones, APA 7; Anexos A–F | 1.1, 1.2, 2.1–2.4, 4.1, 4.4, 5.1 |
| Demostración (≤ 8 min) | Los tres | Video con P3, P4, P6 y P8 (pueden ser grabaciones de la ejecución) | 6.2 |

## Cronograma
**Domingo 22 (hoy)**
1. Mario: crear el proyecto, abrir Cloud Shell, subir el zip, ejecutar `bash setup_cloudshell.sh <ID>`.
   Enviar a Claude cualquier error tal cual (queda también en `ultimo_sql_fallido.sql`).
2. Mario: `bash ejecutar_todo.sh <ID> "" --pausa-p8` grabando pantalla. En cada pausa de P8, avisar a Pedro para que
   actualice Power BI y capture el corte C2.
3. Mario: `permisos --bi-email <correo de Pedro>`; Pedro: `probar-acceso` y captura.
4. Pedro: armar las páginas del tablero con `powerbi/GUIA_POWER_BI.md`.
5. Alexis: redactar capítulos 1 y 2 con `anexos/Anexo_A` y `anexos/Anexo_B`, contratos y DDL.

**Lunes 23**
- Hasta 11:00: `python3 anexos/armar_anexos.py`; escribir los tres hallazgos **con las cifras de BigQuery**;
  completar Anexos C, D, E y F; capítulo 3 con `arquitectura/` y `finops/`.
- 11:00–13:00: grabar y editar la demostración (≤ 8 min).
- 13:00–15:00: revisión cruzada: cada afirmación verificable enlazada a un ID de prueba; credenciales y correos ocultos.
- 15:00–16:00: exportar PDF, armar el zip final y entregar.

## Guion de la demostración (8 minutos)
| Tiempo | Contenido | Qué se muestra |
|---|---|---|
| 0:00–0:45 | Problema y arquitectura | Diagrama del diseño A; capas raw, trusted, curated, control y bi |
| 0:45–2:30 | **P3 reenvío** | `lote L1` repetido: SIN_CAMBIOS, mismo corte C1, intento L1-i2 en la bitácora |
| 2:30–4:30 | **P4 revisión histórica** | Ajuste tardío de febrero: matriz por corte; enero igual; versión SCD Discrecional; D04 en Norte |
| 4:30–6:00 | **P6 conciliación** | Cálculo independiente vs SQL vs tablero para K2 y K3 |
| 6:00–7:45 | **P8 publicación interrumpida** | Tablero en C2 durante la interrupción; reintento y C3 sin duplicados |
| 7:45–8:00 | Cierre | Corte visible y resultados del Anexo E |

## Reglas de honestidad (igual que en el Parcial)
- Solo se presenta como ejecutado en la nube lo que tenga `job_id` de BigQuery en `evidencias/bigquery/`.
- Las cifras de `evidencias/duckdb/` son contraste local.
- F2 y los metadatos de versión son simulados y se declaran como tales.
- Si una prueba falla, se conserva el primer intento y se documenta el nuevo (`--sufijo r2`).
