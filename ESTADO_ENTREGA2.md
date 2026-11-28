# Estado de recuperación y Entrega 2

Fecha de revisión: 25 de noviembre de 2026.

## Lo recuperado

- Se clonó `Owlghoul13/Trabajo-de-Bases-De-Datos-Avanzada` en esta copia local y se creó la rama `codex/entrega-2`. No se ha modificado GitHub.
- `main` contiene 7 commits con análisis exploratorio, generación del catálogo JSON y carga a PostgreSQL. No trae el esquema SQL, README ni módulos de la Entrega 2.
- `Downloads\Todos_Los_Datos` contiene 1.584 FITS (11,82 GB). Sus nombres coinciden exactamente con los 1.584 IDs del catálogo JSON del repositorio.
- El conjunto permite evaluar las cinco consultas: FLAT,SKY en la fecha requerida (100 registros), filtro B (10), tipo de exposición Normal (1.039), rendija 1.6x11 (58) y caja espacial RA/DEC (9).

## Trabajo local preparado

- `schema.sql`: esquema PostgreSQL para metadatos indexables, header JSONB y referencia a cada FITS.
- `spark_etl.py`: lectura paralela de headers por Spark y carga idempotente a PostgreSQL.
- `preprocesamiento.py`: reglas de limpieza y tokenización.
- `representacion.py`: TF-IDF manual y proyección LSI con SVD.
- `optimizacion.py`: K-Means, asignación de documentos a clúster y LSH con firmas/buckets manuales.
- `buscador.py`: CLI híbrida con filtro numérico antes de búsqueda por coseno.
- `benchmark.py`: consultas oficiales, P@5, recall relativo y mediciones de 100.000 repeticiones por escenario.
- Dependencias instaladas en el `.venv` local del proyecto (sin cambiar Python global).

## Pendiente para completar

1. Rotar la contraseña de PostgreSQL que quedó expuesta en los commits públicos. La copia local ya no conserva la contraseña en `cargar_bd.py`, pero los commits anteriores y GitHub aún la contienen.
2. Copiar `.env.example` a `.env`, poner la contraseña rotada y la ruta FITS; no compartir ni subir ese archivo.
3. Iniciar PostgreSQL local (el puerto 5432 no está respondiendo en este momento) y crear/actualizar la tabla con `schema.sql`.
4. Ejecutar el ETL y revisar filas, errores y rutas cargadas.
5. Ejecutar las cinco consultas, revisar manualmente el P@5, completar las especificaciones de hardware (velocidad RAM y tipo de disco) y correr el benchmark normativo.
6. Escribir el informe tipo paper y la presentación de cinco minutos.

Los programas del proyecto aún no se han ejecutado; la versión actual requiere validación con PostgreSQL local antes de entregar.
