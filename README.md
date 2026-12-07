# PC3 · SI807U · Grupo 2 · BI en la nube para el portafolio CAPEX 2026 (Alicorp)

Paquete reproducible de la Tercera Práctica Calificada (2026-II). Implementa una solución por lotes en
**Google BigQuery** (modo sandbox), orquestada desde **Cloud Shell** y consumida con **Power BI Desktop**.
Incluye el caso propio (seis KPIs) y el espacio aislado del Anexo E.

> **Estado de este paquete (versión 3, 29-11-2026).** El flujo completo se ejecutó en **BigQuery** (proyecto del
> grupo, ubicación US, sandbox) el 23-11-2026: 15 de 15 pruebas automáticas conformes, más P7a y P7b. La evidencia
> con `job_id` está en `evidencias/bigquery/`. La repetición de demostración de P8 (sufijo `demo`) tiene su propio
> dataset de control y su propia carpeta, `evidencias/bigquery/anexoe_demo/`, y no se mezcla con la ejecución
> principal. `evidencias/duckdb_referencia/` es contraste local, no evidencia en la nube.

## 1. Qué hay en cada carpeta

| Carpeta / archivo | Contenido |
|---|---|
| `config/espacios.json` | Espacios aislados (`propio`, `anexoe`, `prueba`), fuentes, claves, orden de versión y metadatos de los lotes. |
| `contratos/` | Contrato versionado (v1.0) por fuente: campos, tipos, obligatorios, clave de negocio, regla de versión, cambios de esquema admitidos, zona horaria, tres fechas y campos sensibles. |
| `fuente/` | Extracto del libro del caso **sin campos sensibles** (lo genera `generador/extraer_fuente.py`). |
| `generador/generar_lotes.py` | Generador con **semilla 20261123**. Produce `datos/` y `datos/MANIFIESTO.csv` (MD5 por archivo). |
| `datos/` | Archivos de cada lote: `propio/L0..L3`, `prueba/L0, L1, L1_sin_monto`, `anexoe/L0..L3`. |
| `sql/comun`, `sql/propio`, `sql/anexoe` | DDL de control, capa trusted, objetos candidatos de curated, controles, vistas BI y publicación. |
| `orquestador/pc3.py` | Flujo por lote: contrato → raw → relectura MD5 → trusted → conciliación → candidato → controles → puntero. |
| `orquestador/escenarios.py` | Pruebas P1–P6 y P8 con esperado (cálculo independiente) frente a observado (SQL). |
| `orquestador/operacion.py` | P7: permisos del rol BI, prueba de acceso permitido/denegado, consultas equivalentes y almacenamiento. |
| `independiente/` | Cálculos independientes en Python puro (Anexo E y seis KPIs). Son el contraste exigido en P6 y Anexo E. |
| `arquitectura/` | Diagrama del diseño A y comparación con el diseño B. |
| `finops/` | Precios consultados, supuestos y plantilla de presupuesto. |
| `powerbi/` | Guía de conexión y de las vistas del tablero. |
| `anexos/` | Plantillas de los Anexos A–F (CSV UTF-8) para pegar en el informe. |
| `evidencias/` | Salidas de cada ejecución: `bigquery/` (nube: `anexoe`, `propio`, `prueba` y la repetición `anexoe_demo`), `reproduccion/bigquery/` (reproducción del 29-11-2026) y `duckdb_referencia/` (contraste local). |
| `orquestador/reproduccion.py` | Repite en BigQuery, sin caché y solo en lectura, las consultas que sustentan P1–P8 y las compara con el cálculo independiente. |

## 2. Prerrequisitos

**Obligatorios**
1. Una cuenta Google de administración/ingesta y un proyecto de Google Cloud con BigQuery en modo sandbox
   (sin facturación). El inicio de sesión lo hace una persona del equipo; el paquete no guarda credenciales.
2. Una segunda cuenta Google para el rol BI (solo lectura), para P7 y para conectar Power BI.
3. Cloud Shell (navegador). Trae Python 3 y `gcloud`; `setup_cloudshell.sh` instala `google-cloud-bigquery`.
4. Power BI Desktop con el conector **Google BigQuery**.

**Opcionales**: Python 3.10+ local (para repetir los cálculos independientes o el contraste DuckDB) y un
grabador de pantalla para la demostración.

## 3. Ejecución en la nube (orden)

```bash
# 0) En Cloud Shell: subir el zip (menú ⋮ > Subir) y descomprimir
unzip pc3_g2_capex.zip && cd pc3_g2_capex
bash setup_cloudshell.sh <ID_PROYECTO>
source .venv/bin/activate

# 1) Todo de una vez (Anexo E, caso propio, P5 y FinOps). Con --pausa-p8 se detiene en la interrupción
#    de P8 para actualizar Power BI y capturar que el tablero conserva el corte anterior.
bash ejecutar_todo.sh <ID_PROYECTO> "" --pausa-p8

# 2) P7 · permisos del rol BI (con la cuenta de administración)
python3 orquestador/pc3.py --proyecto <ID_PROYECTO> permisos --espacio propio --bi-email <correo_bi>
# 3) P7 · prueba de acceso (abrir Cloud Shell con la cuenta BI)
python3 orquestador/pc3.py --proyecto <ID_PROYECTO> probar-acceso --espacio propio
```

Ejecución paso a paso (para la demostración o para repetir una prueba):

```bash
P="python3 orquestador/pc3.py --proyecto <ID_PROYECTO>"
$P init --espacio anexoe
$P lote --espacio anexoe --lote L0                 # P1  -> C0
$P lote --espacio anexoe --lote L1                 # P2  -> C1
$P lote --espacio anexoe --lote L1                 # P3  reenvío: SIN_CAMBIOS, sigue C1
$P lote --espacio anexoe --lote L2                 # P4  -> C2
$P lote --espacio anexoe --lote L3 --detener-tras curated_h1   # P8 interrupción: sigue C2
$P lote --espacio anexoe --lote L3                 # P8 reintento -> C3
$P consulta --espacio anexoe --sql "SELECT * FROM {bi}.v_k_historial ORDER BY corte_id, periodo"
```

**Parámetros**: `--espacio` (propio | anexoe | prueba), `--lote` (L0–L3), `--origen` (carpeta alternativa del
lote, por ejemplo `datos/prueba/L1_sin_monto` para P5), `--detener-tras` (paso de curated donde se simula la
interrupción), `--sufijo` (crea datasets nuevos, por ejemplo `r2`, sin borrar una ejecución previa).

**Si una prueba falla**: no borrar nada. Se conserva la evidencia del primer intento y se vuelve a correr con
`--sufijo r2`, documentando qué cambió (regla de la guía para pruebas fallidas). Si una sentencia SQL falla, el
texto exacto queda en `evidencias/bigquery/<espacio>/ultimo_sql_fallido.sql`.

## 4. Cómo funciona la publicación por corte

1. **Contrato**: se validan todos los archivos del intento. Si uno no cumple (por ejemplo, falta `monto`), se
   rechaza el intento completo, se conserva el archivo en raw y el corte vigente no cambia (P5).
2. **raw**: cada línea recibida se guarda con `seq`, `lote_id`, `intento_id`, MD5 y hora de ingesta (UTC). Se
   relee desde BigQuery y se compara el MD5 (lección I3 del Examen Parcial).
3. **trusted**: se reconstruye completa desde raw con `CREATE OR REPLACE TABLE` (el sandbox no admite DML).
   Gana la mayor versión; con igual versión gana el primero recibido; los inválidos quedan en `*_validacion` con
   su motivo (cuarentena). Reenviar un archivo no cambia el estado (P3).
4. **Conciliación**: cada fila recibida se clasifica en INSERTADA, ACTUALIZADA, OMITIDA o RECHAZADA y la suma
   debe igualar las filas de entrada.
5. **Candidato**: si el estado cambió, se escriben las filas del corte nuevo (`corte_id = Cn`) en dims y hechos.
   Un reintento reemplaza solo las filas de ese corte, así que no duplica (P8).
6. **Controles** (unicidad, completitud, integridad, dominio, conciliación, cuarentena, oportunidad): si uno
   BLOQUEANTE falla, no se publica.
7. **Puntero**: `curated.corte_publicado` se reemplaza con una sola sentencia. Todas las vistas BI filtran por
   ese puntero, así que los KPIs cambian juntos o no cambian.

## 5. Qué es real, qué es simulado y qué es contraste

| Elemento | Naturaleza |
|---|---|
| F1 (Real 2026), F3 (atributos de OI) y PB 2026 | Datos del libro del caso; `version`, `fecha_actualizacion_origen` y vigencias son metadatos simulados. |
| Reclasificación de 3 OI en L1, duplicado, actualización e inválidos de L1 | Simulados con el generador y declarados. |
| F2 Ajustes | **Totalmente simulada** (semilla 20261123). |
| Anexo E | Datos ficticios de la guía, transcritos tal cual. |
| `evidencias/duckdb/` | Contraste local. **No es evidencia en la nube.** |
| `evidencias/bigquery/` y datasets `g2_*_control` | Evidencia en la nube, con `job_id` de BigQuery por paso. |

## 6. Limpieza de recursos

```bash
python3 orquestador/pc3.py --proyecto <ID_PROYECTO> limpiar --espacio prueba --confirmo
```
El sandbox no genera costo ni deja servidores encendidos; las tablas expiran solas a los 60 días. Para conservar
la evidencia hasta el examen final, no limpiar `propio` ni `anexoe` antes de la sustentación.

## 7. Contraste local (opcional)

`bash contraste_local.sh` corre el mismo SQL en DuckDB traducido con sqlglot y los cálculos independientes.


## Verificación independiente (levantamiento de observaciones de la PC3)

```bash
# En Cloud Shell, con la cuenta de administración y el entorno activo:
python3 -u orquestador/reproduccion.py --proyecto <ID_PROYECTO>
# Salidas: evidencias/reproduccion/bigquery/resumen_reproduccion.csv y comparacion_python_vs_sql.csv
```
El script no modifica datos ni escribe en los datasets de control. Para repetir todas las pruebas P1–P8 en datasets
nuevos, sin borrar los anteriores: `bash ejecutar_todo.sh <ID_PROYECTO> verif`. El tablero
(`PC3_G2_Tablero_CAPEX.pbix`) se entrega junto con este paquete.
