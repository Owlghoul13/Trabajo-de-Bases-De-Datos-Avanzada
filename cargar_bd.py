"""Carga el catálogo JSON en PostgreSQL usando credenciales del entorno.

Configure DB_HOST, DB_PORT, DB_NAME, DB_USER y DB_PASSWORD antes de ejecutar.
"""

import json
import os
import sys
from pathlib import Path

import psycopg2

from configuracion import cargar_env
from preprocesamiento import semantic_text, tokenize_header

cargar_env()


def cargar_catalogo(archivo_json: Path) -> int:
    with archivo_json.open("r", encoding="utf-8") as f:
        datos = json.load(f)

    conexion = psycopg2.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=os.environ.get("DB_PORT", "5432"),
        dbname=os.environ.get("DB_NAME", "astronomia_bd"),
        user=os.environ.get("DB_USER", "postgres"),
        password=os.environ["DB_PASSWORD"],
    )

    raiz_fits = Path(os.environ.get("FITS_ROOT", "raw_data")).resolve()
    insertados = 0
    try:
        with conexion:
            with conexion.cursor() as cursor:
                query = """
                    INSERT INTO observaciones
                    (archivo_id, ruta_archivo, telescopio, instrumento, objeto_celeste,
                     fecha_observacion, tiempo_exposicion, ra, dec, filtro,
                     tipo_exposicion, configuracion_rendija, header_raw,
                     texto_semantico, tokens)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                            %s::jsonb, %s, %s)
                    ON CONFLICT (archivo_id) DO NOTHING;
                """

                for doc in datos:
                    coords = doc.get("coordenadas") or {}
                    raw = doc.get("header_raw") or {}
                    header = {
                        **raw,
                        "TELESCOP": doc.get("telescopio"),
                        "INSTRUME": doc.get("instrumento"),
                        "OBJECT": doc.get("objeto_celeste"),
                        "DATE-OBS": doc.get("fecha_observacion"),
                        "EXPTIME": doc.get("tiempo_exposicion"),
                        "RA": coords.get("ra"),
                        "DEC": coords.get("dec"),
                    }
                    filename = doc.get("archivo_id")
                    if not filename:
                        continue
                    cursor.execute(
                        query,
                        (
                            filename,
                            str(raiz_fits / filename),
                            doc.get("telescopio"),
                            doc.get("instrumento"),
                            doc.get("objeto_celeste"),
                            doc.get("fecha_observacion"),
                            doc.get("tiempo_exposicion"),
                            coords.get("ra"),
                            coords.get("dec"),
                            raw.get("ESO INS FILT1 NAME"),
                            raw.get("ESO DET EXP TYPE"),
                            raw.get("ESO INS OPTI3 NAME"),
                            json.dumps(header, ensure_ascii=False),
                            semantic_text(header),
                            tokenize_header(header),
                        ),
                    )
                    insertados += cursor.rowcount
    finally:
        conexion.close()

    return insertados


def main() -> int:
    archivo = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("catalogo_observaciones.json")
    if not archivo.is_file():
        print(f"No existe el archivo de catálogo: {archivo}", file=sys.stderr)
        return 2

    try:
        cantidad = cargar_catalogo(archivo)
    except KeyError as exc:
        print(f"Falta configurar la variable de entorno {exc.args[0]}.", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"No se pudo cargar el catálogo: {exc}", file=sys.stderr)
        return 1

    print(f"Carga finalizada: {cantidad} registros nuevos insertados.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
