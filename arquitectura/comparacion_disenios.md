# Comparación de diseños (3.1)

| Criterio | Diseño A · BigQuery sin servidor (elegido) | Diseño B · AWS S3 + EMR + Glue + Athena (clase 5.1) |
|---|---|---|
| Componentes | Cloud Shell (orquestador Python) → BigQuery (datasets raw, trusted, curated, control, bi) → Power BI Desktop (conector nativo) | S3 (archivos) → EMR sobre EC2 (Python, HDFS /raw /processed /curated, Spark → Parquet en S3) → Glue Data Catalog → Athena → gateway ODBC en EC2 Windows → Power BI Service |
| Costo | Sin servidores encendidos; sandbox gratuito (10 GB almacenamiento, 1 TB consultas/mes). Fuera del sandbox: 6,25 USD/TiB procesado | Horas de clúster EMR y de la EC2 del gateway, aunque estén ociosos; Athena cobra por dato escaneado |
| Actualización | Por lote, parametrizada; trusted se reconstruye con CREATE OR REPLACE; publicación por puntero de una fila | Spark reescribe particiones; las tablas Hive/Glue no admiten UPDATE salvo formato Iceberg |
| Operación | Nada que apagar; las tablas del sandbox expiran a los 60 días | Crear y terminar el clúster; el HDFS del clúster es efímero y lo persistente debe ir a S3 |
| Seguridad | Acceso por dataset: el rol BI solo lee `*_bi` (dataset autorizado); administración separada | Roles IAM para S3, EMR, Glue y Athena; credenciales del gateway |
| Conexión BI | Conector nativo de Power BI, sin driver | Driver ODBC de Athena y gateway para Power BI Service |
| Riesgo para el plazo | Bajo: no requiere tarjeta ni drivers | Alto: requiere cuenta AWS habilitada, clúster y gateway |

**Decisión**: se implementa A porque cumple las capas, la publicación atómica y la separación de roles con costo
cero y sin recursos que apagar, y el volumen del caso (miles de filas) no justifica un clúster. B queda como
alternativa documentada y **no ejecutada**; es la arquitectura de referencia de la clase 5.1 y sería la opción si
el volumen exigiera Spark.

**Restricción del sandbox que condiciona el diseño**: no admite DML (INSERT, UPDATE, MERGE) ni streaming. Por eso
las capas se reconstruyen con DDL (`CREATE OR REPLACE TABLE … AS SELECT`), los registros de control se agregan con
cargas batch y cada corte se guarda como instantánea con su `corte_id`.

El diagrama (`diagrama_disenio_A.png`) muestra lo **diseñado**. Pasa a ser diagrama **implementado** cuando
`evidencias/bigquery/` contenga los `job_id` de cada capa.
