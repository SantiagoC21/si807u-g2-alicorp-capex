# Evidencias
- `bigquery/<espacio>/`: se llena al ejecutar en la nube. Es la única evidencia de ejecución en la nube
  (bitácora, jobs con `job_id`, controles, conciliación, pruebas, consultas exportadas).
- `duckdb_referencia/<espacio>/`: corrida de contraste local hecha al preparar el paquete (22-11-2026) con el mismo
  SQL traducido a DuckDB. **No es evidencia en la nube**; sirve para comparar.
