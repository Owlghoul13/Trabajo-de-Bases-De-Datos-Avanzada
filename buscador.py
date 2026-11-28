"""CLI para filtros numéricos y búsqueda semántica híbrida."""

from __future__ import annotations

import argparse
import os
from typing import Any, Sequence

import numpy as np
import psycopg2

from configuracion import cargar_env
from optimizacion import KMeansIndex, LSHIndex
from preprocesamiento import tokenize_query, tokenize_header
from representacion import Representacion

cargar_env()


MODELOS = ("tfidf", "lsi", "tfidf-kmeans", "tfidf-lsh", "lsi-kmeans", "lsi-lsh")


def cargar_documentos() -> list[dict[str, Any]]:
    connection = psycopg2.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=os.environ.get("DB_PORT", "5432"),
        dbname=os.environ.get("DB_NAME", "astronomia_bd"),
        user=os.environ.get("DB_USER", "postgres"),
        password=os.environ["DB_PASSWORD"],
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT archivo_id, ruta_archivo, telescopio, instrumento,
                       objeto_celeste, fecha_observacion::text,
                       tiempo_exposicion, ra, dec, filtro, tipo_exposicion,
                       configuracion_rendija, header_raw, texto_semantico, tokens
                FROM observaciones
                ORDER BY archivo_id
            """)
            columns = [column.name for column in cursor.description]
            docs = [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        connection.close()

    for doc in docs:
        raw = doc.get("header_raw") or {}
        # Conserva DATE-OBS original para comparar los filtros horarios con
        # la representación del FITS, sin conversión de zona horaria SQL.
        doc["fecha_observacion"] = raw.get("DATE-OBS") or doc.get("fecha_observacion")
        if not doc.get("tokens"):
            doc["tokens"] = tokenize_header(raw)
    return docs


class SearchEngine:
    def __init__(self, documents: Sequence[dict[str, Any]], rank: int = 100):
        self.documents = list(documents)
        self.representation = Representacion([doc.get("tokens") or [] for doc in self.documents], rank)
        self.optimizers: dict[tuple[str, str], Any] = {}
        for base in ("tfidf", "lsi"):
            matrix = self.representation.matriz(base)
            self.optimizers[(base, "kmeans")] = KMeansIndex(matrix)
            self.optimizers[(base, "lsh")] = LSHIndex(matrix)

    @staticmethod
    def _within(value: Any, lower: Any, upper: Any, strict: bool = False) -> bool:
        if value is None:
            return False
        try:
            number = float(value)
            if lower is not None and (number <= lower if strict else number < lower):
                return False
            if upper is not None and (number >= upper if strict else number > upper):
                return False
            return True
        except (TypeError, ValueError):
            return False

    def filter_indices(self, filters: dict[str, Any] | None = None) -> list[int]:
        filters = filters or {}
        result: list[int] = []
        for index, doc in enumerate(self.documents):
            date = doc.get("fecha_observacion")
            if filters.get("date_from") and (date is None or str(date) < filters["date_from"]):
                continue
            if filters.get("date_to") and (date is None or str(date) > filters["date_to"]):
                continue
            # RA/DEC usan límites estrictos, como indica la pauta de relevancia.
            if not self._within(doc.get("ra"), filters.get("ra_min"), filters.get("ra_max"), strict=True):
                if filters.get("ra_min") is not None or filters.get("ra_max") is not None:
                    continue
            if not self._within(doc.get("dec"), filters.get("dec_min"), filters.get("dec_max"), strict=True):
                if filters.get("dec_min") is not None or filters.get("dec_max") is not None:
                    continue
            if not self._within(doc.get("tiempo_exposicion"), filters.get("exptime_min"), filters.get("exptime_max")):
                if filters.get("exptime_min") is not None or filters.get("exptime_max") is not None:
                    continue
            result.append(index)
        return result

    def buscar(
        self,
        query: str = "",
        modelo: str = "tfidf",
        filtros: dict[str, Any] | None = None,
        k: int = 5,
        exhaustiva: bool = False,
    ) -> list[dict[str, Any]]:
        if modelo not in MODELOS:
            raise ValueError(f"Modelo no reconocido: {modelo}")
        # La reducción numérica se realiza antes de consultar los índices semánticos.
        filtrados = self.filter_indices(filtros)
        if not query.strip():
            docs = [self.documents[i] for i in filtrados]
            return sorted(docs, key=lambda d: d.get("archivo_id") or "")[:k]

        base, _, optimizador = modelo.partition("-")
        query_tokens = tokenize_query(query)
        query_vector = self.representation.consulta(query_tokens, base)
        matrix = self.representation.matriz(base)
        candidates = set(filtrados)

        # Si los filtros numéricos ya redujeron mucho el universo, puntuar
        # directamente ese subconjunto es más útil que aplicar un índice
        # aproximado que podría eliminar todos sus documentos.
        umbral_aproximado = max(k * 10, int(np.ceil(len(self.documents) * 0.25)))
        if optimizador and not exhaustiva and len(candidates) > umbral_aproximado:
            index = self.optimizers[(base, optimizador)]
            if optimizador == "kmeans":
                indexed = index.candidates(query_vector, minimum=k)
            else:
                indexed = index.candidates(query_vector, minimum=k)
            narrowed = candidates.intersection(indexed)
            # Evita resultados vacíos o demasiado cortos ante filtros selectivos.
            if len(narrowed) >= min(k, len(candidates)):
                candidates = narrowed

        if not candidates:
            return []
        candidate_list = np.fromiter(sorted(candidates), dtype=np.int64)
        similarities = matrix[candidate_list] @ query_vector
        order = np.argsort(similarities)[::-1][:k]
        results: list[dict[str, Any]] = []
        for position in order:
            doc = dict(self.documents[int(candidate_list[position])])
            doc["similitud"] = float(similarities[position])
            results.append(doc)
        return results


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--consulta", default="", help="Texto libre opcional")
    parser.add_argument("--modelo", choices=MODELOS, default="tfidf")
    parser.add_argument("-k", type=int, default=5)
    parser.add_argument("--fecha-desde")
    parser.add_argument("--fecha-hasta")
    parser.add_argument("--ra-min", type=float)
    parser.add_argument("--ra-max", type=float)
    parser.add_argument("--dec-min", type=float)
    parser.add_argument("--dec-max", type=float)
    parser.add_argument("--exptime-min", type=float)
    parser.add_argument("--exptime-max", type=float)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if args.k <= 0:
        raise SystemExit("k debe ser mayor que cero.")
    filters = {
        "date_from": args.fecha_desde,
        "date_to": args.fecha_hasta,
        "ra_min": args.ra_min,
        "ra_max": args.ra_max,
        "dec_min": args.dec_min,
        "dec_max": args.dec_max,
        "exptime_min": args.exptime_min,
        "exptime_max": args.exptime_max,
    }
    engine = SearchEngine(cargar_documentos())
    results = engine.buscar(args.consulta, args.modelo, filters, args.k)
    if not results:
        print("Sin resultados para esos filtros y esa consulta.")
        return 0
    for rank, doc in enumerate(results, start=1):
        score = doc.get("similitud")
        score_text = f" | coseno={score:.4f}" if score is not None else ""
        print(f"{rank}. {doc.get('archivo_id')} | {doc.get('ruta_archivo')}"
              f"{score_text} | OBJECT={doc.get('objeto_celeste')}"
              f" | DATE-OBS={doc.get('fecha_observacion')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
