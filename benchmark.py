"""Benchmark de seis escenarios y evaluación de precisión/fidelidad.

De forma predeterminada ejecuta 100.000 consultas por escenario. La suite de
cinco consultas se recorre en orden para distribuir las mediciones.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import time
from pathlib import Path

import numpy as np
import psutil

from buscador import MODELOS, SearchEngine, cargar_documentos


SUITE = [
    {
        "id": "A",
        "query": "flat sky",
        "filters": {"date_from": "2026-09-05T00:00:00", "date_to": "2026-09-05T23:59:59"},
    },
    {"id": "B", "query": "filt b", "filters": {}},
    {"id": "C", "query": "exp type normal", "filters": {}},
    {"id": "D", "query": "ins opti 1.6x11", "filters": {}},
    {"id": "E", "query": "", "filters": {"ra_min": 84.0, "ra_max": 85.0,
                                                  "dec_min": -70.0, "dec_max": -69.0}},
]
ESCENARIOS = MODELOS


def es_relevante(doc: dict, prueba: str) -> bool:
    header = doc.get("header_raw") or {}
    if prueba == "A":
        date = str(doc.get("fecha_observacion") or "")
        return doc.get("objeto_celeste") == "FLAT,SKY" and date.startswith("2026-09-05")
    if prueba == "B":
        return doc.get("filtro") == "B" or header.get("ESO INS FILT1 NAME") == "B"
    if prueba == "C":
        return doc.get("tipo_exposicion") == "Normal" or header.get("ESO DET EXP TYPE") == "Normal"
    if prueba == "D":
        return doc.get("configuracion_rendija") == "1.6x11" or header.get("ESO INS OPTI3 NAME") == "1.6x11"
    if prueba == "E":
        ra, dec = doc.get("ra"), doc.get("dec")
        return ra is not None and dec is not None and 84 < ra < 85 and -70 < dec < -69
    return False


def evaluar_precision(engine: SearchEngine) -> list[dict]:
    rows: list[dict] = []
    for test in SUITE:
        for model in ("tfidf", "lsi"):
            results = engine.buscar(test["query"], model, test["filters"], k=5)
            relevant = sum(es_relevante(doc, test["id"]) for doc in results)
            rows.append({"prueba": test["id"], "modelo": model,
                         "relevantes_en_top5": relevant, "precision_at_5": relevant / 5})
    for model in ("tfidf", "lsi"):
        values = [row["precision_at_5"] for row in rows if row["modelo"] == model]
        rows.append({"prueba": "Promedio", "modelo": model,
                     "relevantes_en_top5": "", "precision_at_5": float(np.mean(values))})
    return rows


def detalle_precision(engine: SearchEngine) -> list[dict]:
    """Top 5 y campos de evidencia para la revisión manual de relevancia."""
    rows: list[dict] = []
    for test in SUITE:
        for model in ("tfidf", "lsi"):
            results = engine.buscar(test["query"], model, test["filters"], k=5)
            for rank, doc in enumerate(results, start=1):
                rows.append({
                    "prueba": test["id"], "modelo": model, "ranking": rank,
                    "archivo_id": doc.get("archivo_id"),
                    "objetivo": doc.get("objeto_celeste"),
                    "fecha_obs": doc.get("fecha_observacion"),
                    "filtro": doc.get("filtro"),
                    "tipo_exposicion": doc.get("tipo_exposicion"),
                    "rendija": doc.get("configuracion_rendija"),
                    "ra": doc.get("ra"), "dec": doc.get("dec"),
                    "similitud": doc.get("similitud"),
                    "relevante_segun_criterio": es_relevante(doc, test["id"]),
                })
    return rows


def evaluar_fidelidad(engine: SearchEngine) -> list[dict]:
    rows: list[dict] = []
    optimized = ("tfidf-kmeans", "tfidf-lsh", "lsi-kmeans", "lsi-lsh")
    for test in SUITE:
        for model in optimized:
            base = model.split("-")[0]
            exact_ids = [doc["archivo_id"] for doc in
                         engine.buscar(test["query"], base, test["filters"], k=10)]
            fast_ids = [doc["archivo_id"] for doc in
                        engine.buscar(test["query"], model, test["filters"], k=10)]
            denominator = len(exact_ids)
            overlap = len(set(exact_ids) & set(fast_ids))
            rows.append({"prueba": test["id"], "modelo": model,
                         "recuperados_del_top10_exhaustivo": overlap,
                         "base_top10": denominator,
                         "recall_relativo": overlap / denominator if denominator else 1.0})
    for model in optimized:
        values = [row["recall_relativo"] for row in rows if row["modelo"] == model]
        rows.append({"prueba": "Promedio", "modelo": model,
                     "recuperados_del_top10_exhaustivo": "", "base_top10": "",
                     "recall_relativo": float(np.mean(values))})
    return rows


def estadisticas(samples: list[float]) -> dict[str, float]:
    values = np.asarray(samples, dtype=np.float64)
    q1, median, q3 = np.quantile(values, [0.25, 0.5, 0.75])
    return {
        "MIN": float(np.min(values)),
        "Q1": float(q1),
        "MEDIAN": float(median),
        "Q3": float(q3),
        "MAX": float(np.max(values)),
        "IQR": float(q3 - q1),
        "MEAN": float(np.mean(values)),
        "STD": float(np.std(values, ddof=1)) if len(values) > 1 else 0.0,
    }


def medir(engine: SearchEngine, repetitions: int, output: Path) -> list[dict]:
    process = psutil.Process(os.getpid())
    rows: list[dict] = []
    for model in ESCENARIOS:
        elapsed_ms: list[float] = []
        memory_mb: list[float] = []
        # Calentamiento previo excluido de las estadísticas.
        for iteration in range(min(50, repetitions)):
            test = SUITE[iteration % len(SUITE)]
            engine.buscar(test["query"], model, test["filters"], k=10)
        for iteration in range(repetitions):
            test = SUITE[iteration % len(SUITE)]
            started = time.perf_counter_ns()
            engine.buscar(test["query"], model, test["filters"], k=10)
            ended = time.perf_counter_ns()
            elapsed_ms.append((ended - started) / 1_000_000)
            memory_mb.append(process.memory_info().rss / (1024 * 1024))
        row = {"escenario": model}
        row.update({f"tiempo_ms_{key}": value for key, value in estadisticas(elapsed_ms).items()})
        row.update({f"ram_mb_{key}": value for key, value in estadisticas(memory_mb).items()})
        rows.append(row)
        print(f"{model}: {repetitions:,} repeticiones completadas.")

    output.mkdir(parents=True, exist_ok=True)
    with (output / "rendimiento.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return rows


def escribir_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=100_000,
                        help="Repeticiones por escenario (mínimo normativo: 100000)")
    parser.add_argument("--output", default="benchmark_results")
    parser.add_argument("--skip-timing", action="store_true",
                        help="Solo calcula P@5 y recall relativo")
    args = parser.parse_args()
    if args.repetitions <= 0:
        parser.error("--repetitions debe ser mayor que cero")

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    docs = cargar_documentos()
    engine = SearchEngine(docs)
    escribir_csv(output / "precision_at_5.csv", evaluar_precision(engine))
    escribir_csv(output / "p5_revision_manual.csv", detalle_precision(engine))
    escribir_csv(output / "recall_relativo.csv", evaluar_fidelidad(engine))
    if not args.skip_timing:
        medir(engine, args.repetitions, output)

    machine = psutil.virtual_memory()
    environment = {
        "sistema_operativo": platform.platform(),
        "procesador": platform.processor(),
        "nucleos_logicos": psutil.cpu_count(logical=True),
        "memoria_total_gb": round(machine.total / (1024 ** 3), 2),
        "archivos_indexados": len(docs),
        "repeticiones_por_escenario": None if args.skip_timing else args.repetitions,
        "nota": "Completar en el informe modelo/velocidad de RAM y tipo de disco (SSD/HDD).",
    }
    (output / "entorno.json").write_text(json.dumps(environment, indent=2, ensure_ascii=False),
                                         encoding="utf-8")
    print(f"Resultados guardados en {output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
