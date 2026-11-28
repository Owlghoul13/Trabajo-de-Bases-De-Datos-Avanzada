"""ETL paralelo FITS -> PostgreSQL con Spark.

Los archivos binarios se mantienen en el almacenamiento de archivos existente;
PostgreSQL recibe metadatos, el header completo y la ruta localizable del FITS.
"""

from __future__ import annotations

import argparse
import math
import os
from functools import partial
from pathlib import Path
from typing import Any, Iterable

from astropy.io import fits
from astropy.io.fits.card import Undefined
from pyspark import StorageLevel
from pyspark.sql import SparkSession

from configuracion import cargar_env
from preprocesamiento import semantic_text, tokenize_header

cargar_env()


INSERT_SQL = """
    INSERT INTO observaciones
    (archivo_id, ruta_archivo, telescopio, instrumento, objeto_celeste,
     fecha_observacion, tiempo_exposicion, ra, dec, filtro, tipo_exposicion,
     configuracion_rendija, header_raw, texto_semantico, tokens)
    VALUES %s
    ON CONFLICT (archivo_id) DO UPDATE SET
        ruta_archivo = EXCLUDED.ruta_archivo,
        telescopio = EXCLUDED.telescopio,
        instrumento = EXCLUDED.instrumento,
        objeto_celeste = EXCLUDED.objeto_celeste,
        fecha_observacion = EXCLUDED.fecha_observacion,
        tiempo_exposicion = EXCLUDED.tiempo_exposicion,
        ra = EXCLUDED.ra,
        dec = EXCLUDED.dec,
        filtro = EXCLUDED.filtro,
        tipo_exposicion = EXCLUDED.tipo_exposicion,
        configuracion_rendija = EXCLUDED.configuracion_rendija,
        header_raw = EXCLUDED.header_raw,
        texto_semantico = EXCLUDED.texto_semantico,
        tokens = EXCLUDED.tokens
"""


def _json_value(value: Any) -> Any:
    if value is None or isinstance(value, Undefined):
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (str, list, dict)):
        return value
    return str(value)


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _extract_partition(paths: Iterable[str]):
    """Cada executor abre solo el header primario, sin cargar la imagen FITS."""
    for path in paths:
        try:
            raw_header = fits.getheader(path, ext=0)
            header = {str(key): _json_value(value) for key, value in raw_header.items()
                      if key and key not in ("COMMENT", "HISTORY")}
            coords = {
                "ra": _number(header.get("RA")),
                "dec": _number(header.get("DEC")),
            }
            doc = {
                "archivo_id": Path(path).name,
                "ruta_archivo": str(Path(path).resolve()),
                "telescopio": header.get("TELESCOP"),
                "instrumento": header.get("INSTRUME"),
                "objeto_celeste": header.get("OBJECT"),
                "fecha_observacion": header.get("DATE-OBS"),
                "tiempo_exposicion": _number(header.get("EXPTIME")),
                "ra": coords["ra"],
                "dec": coords["dec"],
                "filtro": header.get("ESO INS FILT1 NAME"),
                "tipo_exposicion": header.get("ESO DET EXP TYPE"),
                "configuracion_rendija": header.get("ESO INS OPTI3 NAME"),
                "header_raw": header,
                "texto_semantico": semantic_text(header),
                "tokens": tokenize_header(header),
            }
            yield (True, doc)
        except Exception as exc:
            yield (False, {"ruta": path, "error": f"{type(exc).__name__}: {exc}"})


def _write_partition(
    rows: Iterable[dict[str, Any]],
    db_config: dict[str, str],
) -> None:
    batch = list(rows)
    if not batch:
        return

    import psycopg2
    from psycopg2.extras import Json, execute_values

    connection = psycopg2.connect(**db_config)
    try:
        values = [
            (
                doc["archivo_id"], doc["ruta_archivo"], doc["telescopio"],
                doc["instrumento"], doc["objeto_celeste"], doc["fecha_observacion"],
                doc["tiempo_exposicion"], doc["ra"], doc["dec"], doc["filtro"],
                doc["tipo_exposicion"], doc["configuracion_rendija"],
                Json(doc["header_raw"]), doc["texto_semantico"], doc["tokens"],
            )
            for doc in batch
        ]
        with connection:
            with connection.cursor() as cursor:
                execute_values(cursor, INSERT_SQL, values, page_size=250)
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=os.environ.get("FITS_ROOT", "raw_data"),
                        help="Carpeta accesible por todos los workers de Spark")
    parser.add_argument("--partitions", type=int, default=0,
                        help="Particiones Spark; por defecto se usan hasta 8")
    parser.add_argument("--errors", default="etl_errors.csv",
                        help="CSV de archivos que no se pudieron leer")
    args = parser.parse_args()

    root = Path(args.input).expanduser().resolve()
    if not root.is_dir():
        parser.error(f"No existe la carpeta FITS: {root}")
    if "DB_PASSWORD" not in os.environ:
        parser.error("Configura DB_PASSWORD en el entorno antes de iniciar Spark.")

    # .env se carga en el proceso conductor. Spark no garantiza que esas
    # variables añadidas en Python lleguen a los workers; se pasan en la
    # función serializada que escribe cada partición.
    db_config = {
        "host": os.environ.get("DB_HOST", "localhost"),
        "port": os.environ.get("DB_PORT", "5432"),
        "dbname": os.environ.get("DB_NAME", "astronomia_bd"),
        "user": os.environ.get("DB_USER", "postgres"),
        "password": os.environ["DB_PASSWORD"],
    }

    paths = sorted(str(path) for path in root.rglob("*")
                   if path.is_file() and path.suffix.lower() == ".fits")
    if not paths:
        parser.error(f"No se encontraron archivos FITS en {root}")

    partitions = args.partitions or min(8, len(paths))
    spark = SparkSession.builder.appName("BDA-FITS-ETL").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    processed = (
        spark.sparkContext.parallelize(paths, partitions)
        .mapPartitions(_extract_partition)
        .persist(StorageLevel.MEMORY_AND_DISK)
    )

    try:
        failures = processed.filter(lambda item: not item[0]).map(lambda item: item[1]).collect()
        if failures:
            import csv
            with open(args.errors, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=["ruta", "error"])
                writer.writeheader()
                writer.writerows(failures)

        valid = processed.filter(lambda item: item[0]).map(lambda item: item[1])
        valid.foreachPartition(partial(_write_partition, db_config=db_config))
        loaded = len(paths) - len(failures)
        print(f"ETL completado: {loaded} headers enviados a PostgreSQL; "
              f"{len(failures)} archivos quedaron en {args.errors}.")
        return 0 if not failures else 1
    finally:
        processed.unpersist()
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
