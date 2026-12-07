-- PC4: misma OI, vigente_desde y fecha_actualizacion_origen con contenido distinto = CONFLICTO (no gana el primero).
CREATE OR REPLACE TABLE g2_pc4prueba_trusted.f3_catalogo_validacion AS
SELECT * REPLACE (COALESCE(motivo_rechazo,
  IF(MIN(IF(motivo_rechazo IS NULL, linea, NULL)) OVER w <> MAX(IF(motivo_rechazo IS NULL, linea, NULL)) OVER w,
     'CONFLICTO: misma clave y versión con contenido distinto', NULL)) AS motivo_rechazo)
FROM g2_pc4prueba_trusted.f3_catalogo_validacion
WINDOW w AS (PARTITION BY oi, vigente_desde, fecha_actualizacion_origen)