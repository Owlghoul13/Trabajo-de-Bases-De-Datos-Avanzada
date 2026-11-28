# Gestión de datos astronómicos

Proyecto semestral de Big Data (UDP, 2026-2) sobre headers FITS del instrumento X-shooter.

## Estado recuperado

- La rama `main` contiene los scripts y resultados del análisis exploratorio de la primera entrega.
- `catalogo_observaciones.json` contiene 1.584 registros y sus nombres coinciden con los 1.584 FITS encontrados en `Downloads\Todos_Los_Datos`.
- Esta copia local de trabajo usa la rama `codex/entrega-2`; no se han enviado cambios a GitHub.
- `cargar_bd.py` ya no guarda credenciales en el código: usa variables de entorno. La credencial que estaba publicada debe rotarse en PostgreSQL; este cambio local no la elimina de los commits antiguos ni del repositorio remoto.

## Preparación

Se necesita Python, Java compatible con Spark, PostgreSQL y los paquetes de `requirements.txt`. En PowerShell, dentro de la carpeta del proyecto:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Crear la base de datos `astronomia_bd` y ejecutar `schema.sql` desde pgAdmin o `psql`. Copiar `.env.example` a `.env` y poner ahí las credenciales locales rotadas y la ruta real a `Todos_Los_Datos`; `.env` se carga localmente y está excluido de Git.

```powershell
Copy-Item .env.example .env
# Abrir .env localmente y completar sus valores; no compartirlo ni subirlo.
```

No guardar la contraseña en archivos que se suban a GitHub. `.env` está excluido por `.gitignore`; `.env.example` contiene solo valores de muestra.

## ETL paralelo

Con los FITS accesibles desde todos los workers de Spark, ejecutar:

```powershell
spark-submit --master "local[*]" spark_etl.py --input "$env:FITS_ROOT"
```

El trabajo distribuye la lectura de headers, tokeniza los metadatos, guarda campos consultables y el header JSONB en PostgreSQL, y conserva la ruta del FITS. Los binarios permanecen en el almacenamiento de archivos. Los errores de lectura quedan registrados en `etl_errors.csv`.

## Representación y búsqueda

`preprocesamiento.py` implementa la limpieza secuencial. `representacion.py` calcula TF-IDF manual y reduce el rango con SVD para proyectar documentos y consultas a LSI. `optimizacion.py` construye las asignaciones documento-clúster de K-Means y las firmas/buckets de LSH. `buscador.py` aplica primero los filtros numéricos y después ordena por similitud de coseno.

Ejemplos:

```powershell
python buscador.py --consulta "flat sky" --fecha-desde "2026-09-05T00:00:00" --fecha-hasta "2026-09-05T23:59:59" --modelo tfidf
python buscador.py --ra-min 84 --ra-max 85 --dec-min -70 --dec-max -69 --modelo lsi-lsh
```

## Evaluación

`benchmark.py` incluye las cinco consultas exigidas, P@5 para TF-IDF/LSI, fidelidad del top 10 de los índices aproximados y estadísticas de latencia/RAM para los seis escenarios. El benchmark completo usa 100.000 repeticiones por escenario y puede tomar tiempo; `--skip-timing` calcula solo las métricas de precisión y fidelidad.

```powershell
python benchmark.py --repetitions 100000
```

Los CSV y el resumen del entorno se escriben en `benchmark_results/`, excluida de Git. `p5_revision_manual.csv` deja los campos para revisar visualmente cada uno de los resultados. El reporte conserva latencia y RSS del proceso. Para completar la descripción de hardware, agrega la velocidad de la RAM y el tipo/modelo del disco usado; durante la ejecución cierra las aplicaciones demandantes como pide la pauta.
