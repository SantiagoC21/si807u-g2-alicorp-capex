# Guía del tablero (Power BI Desktop conectado a BigQuery)

El tablero se conecta a la **capa analítica en la nube** (datasets `*_bi`), no al Excel. Esto reemplaza la
conexión por Power Query al libro que se observó en el Examen Parcial (PA7).

## 1. Conexión
1. Obtener datos → Base de datos → **Google BigQuery** → Iniciar sesión con la **cuenta BI** (no la de administración).
2. En el navegador: proyecto del grupo → `g2_propio_bi` → marcar `v_corte_publicado`, `v_kpi_base`, `v_kpi_mensual`,
   `v_kpi_historial`, `v_ejecucion_detalle`, `v_ajustes_detalle`, `v_periodos_revisados`, `v_cambios_ultimo_corte`.
   Modo **Importar**.
3. Repetir con `g2_anexoe_bi`: `v_corte_publicado`, `v_k_mensual`, `v_k_historial`, `v_devoluciones_detalle`,
   `v_cambios_ultimo_corte` (renombrar en Power BI con prefijo `E_` para no confundirlas).
4. Si aparece un error de la Storage API, en Power Query → Editor avanzado cambiar la primera línea a
   `GoogleBigQuery.Database([UseStorageApi=false])`.

## 2. Medidas DAX sobre `v_kpi_base` (las razones se calculan desde numerador y denominador)

```DAX
Bruto = IF(HASONEVALUE(v_kpi_base[moneda]), SUM(v_kpi_base[real_bruto]))
Ajustes = IF(HASONEVALUE(v_kpi_base[moneda]), SUM(v_kpi_base[ajustes]))
Neto = [Bruto] - [Ajustes]
PB = IF(HASONEVALUE(v_kpi_base[moneda]), SUM(v_kpi_base[pb]))
Neto acumulado = CALCULATE([Neto], FILTER(ALL(v_kpi_base[mes]), v_kpi_base[mes] <= MAX(v_kpi_base[mes])))
PB acumulado = CALCULATE([PB], FILTER(ALL(v_kpi_base[mes]), v_kpi_base[mes] <= MAX(v_kpi_base[mes])))
K3 Avance acumulado = DIVIDE([Neto acumulado], [PB acumulado])
Neto mes anterior = CALCULATE([Neto], FILTER(ALL(v_kpi_base[mes]), v_kpi_base[mes] = EDATE(MAX(v_kpi_base[mes]), -1)))
K4 Variación mensual = DIVIDE([Neto] - [Neto mes anterior], [Neto mes anterior])
K5 Tasa ajuste tardío = DIVIDE(SUM(v_kpi_base[ajustes_tardios]), [Bruto])
K6 No discrecional = DIVIDE(CALCULATE([Neto], v_kpi_base[grupo_clasificacion] = "No discrecional"), [Neto])
Texto corte = "Corte " & MAX(v_corte_publicado[corte_id]) & " · publicado " &
    FORMAT(MAX(v_corte_publicado[publicacion_hora_lima]), "dd/mm/yyyy hh:nn") & " (Lima) · lotes " & MAX(v_corte_publicado[lotes])
```
`HASONEVALUE(moneda)` impide sumar PEN y USD: el segmentador de moneda debe ser de **selección única**.

## 3. Páginas
**Ejecutiva**: segmentadores de período (`periodo`), moneda, frente y sociedad; tarjetas K1, K2, K3 (con umbral
80 %), K4, K5 (umbral 0,10 %) y K6 (banda 50–60 %); gráfico de líneas bruto, neto y PB por mes; tarjeta con
`Texto corte` en la esquina superior.

**Diagnóstica**: matriz `v_kpi_historial` (filas período, columnas corte, valor neto) para ver qué meses cambiaron
entre cortes; tabla `v_periodos_revisados`; tabla `v_cambios_ultimo_corte` (registros que explican la diferencia);
tabla `v_ajustes_detalle` filtrada por `es_tardio` con clasificación histórica y actual; detalle por OI desde
`v_ejecucion_detalle`. Misma tarjeta de corte.

**Anexo E**: matriz `E_v_k_historial` (corte × mes: bruto, devuelto, neto), tabla `E_v_k_mensual` y tarjeta de corte.

## 4. Evidencias que salen del tablero
- **P8**: ejecutar `ejecutar_todo.sh` con `--pausa-p8`; en la pausa, Actualizar en Power BI y capturar que ambas
  páginas muestran **C2**; luego Enter y volver a actualizar para capturar **C3**.
- **P6**: anotar los valores de K2 (neto) y K3 (avance) del tablero para C3 en
  `evidencias/bigquery/propio/P6_conciliacion_kpis.csv` (columna `tablero_power_bi`), con los mismos filtros.
- **P7**: la conexión con la cuenta BI solo ve el dataset `*_bi`.
