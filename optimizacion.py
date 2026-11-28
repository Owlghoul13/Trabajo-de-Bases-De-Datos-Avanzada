"""Estructuras de K-Means y LSH; asignaciones y buckets programados a mano."""

from __future__ import annotations

from collections import defaultdict

import numpy as np


class KMeansIndex:
    def __init__(self, vectors: np.ndarray, k: int = 8, max_iter: int = 60, seed: int = 26):
        self.vectors = np.asarray(vectors, dtype=np.float64)
        n_docs = len(self.vectors)
        if n_docs == 0 or self.vectors.shape[1] == 0:
            self.centroids = np.zeros((0, 0), dtype=np.float64)
            self.labels = np.zeros(n_docs, dtype=np.int64)
            return

        cluster_count = min(max(1, k), n_docs)
        rng = np.random.default_rng(seed)
        chosen = rng.choice(n_docs, size=cluster_count, replace=False)
        self.centroids = self.vectors[chosen].copy()
        self.labels = np.full(n_docs, -1, dtype=np.int64)
        squared_norms = np.einsum("ij,ij->i", self.vectors, self.vectors)

        for _ in range(max_iter):
            centroid_norms = np.einsum("ij,ij->i", self.centroids, self.centroids)
            distances = squared_norms[:, None] + centroid_norms[None, :] - 2 * (self.vectors @ self.centroids.T)
            new_labels = np.argmin(distances, axis=1)
            if np.array_equal(new_labels, self.labels):
                break
            self.labels = new_labels
            updated = self.centroids.copy()
            for cluster in range(cluster_count):
                members = self.vectors[self.labels == cluster]
                if len(members):
                    updated[cluster] = members.mean(axis=0)
            self.centroids = updated

        # Mapa explícito documento -> clúster para restringir cada búsqueda.
        self.document_cluster = {index: int(label) for index, label in enumerate(self.labels)}

    def candidates(self, query: np.ndarray, minimum: int = 10) -> set[int]:
        if not len(self.centroids):
            return set()
        distances = np.sum((self.centroids - query[None, :]) ** 2, axis=1)
        target = min(len(self.vectors), max(minimum * 10, int(np.ceil(len(self.vectors) * 0.25))))
        found: set[int] = set()
        for relevant in np.argsort(distances):
            found.update(
                doc for doc, cluster in self.document_cluster.items()
                if cluster == int(relevant)
            )
            if len(found) >= target:
                break
        return found


class LSHIndex:
    def __init__(self, vectors: np.ndarray, bits: int = 16, seed: int = 26):
        self.vectors = np.asarray(vectors, dtype=np.float64)
        dimensions = self.vectors.shape[1] if self.vectors.ndim == 2 else 0
        self.bits = max(1, bits)
        rng = np.random.default_rng(seed)
        # Hiperplanos aleatorios normalizados; firmas, colisiones y buckets
        # se calculan explícitamente en este módulo.
        self.hyperplanes = rng.normal(size=(self.bits, dimensions)) if dimensions else np.zeros((self.bits, 0))
        self.buckets: dict[int, list[int]] = defaultdict(list)
        self.signatures: list[int] = []
        self._neighbor_cache: dict[int, list[int]] = {}
        for doc_index, vector in enumerate(self.vectors):
            signature = self._signature(vector)
            self.signatures.append(signature)
            self.buckets[signature].append(doc_index)

    def _signature(self, vector: np.ndarray) -> int:
        if not self.hyperplanes.shape[1]:
            return 0
        projections = self.hyperplanes @ vector
        signature = 0
        for bit, projection in enumerate(projections):
            if projection >= 0:
                signature |= 1 << bit
        return signature

    def candidates(self, query: np.ndarray, minimum: int = 5) -> set[int]:
        if not self.vectors.size:
            return set()
        signature = self._signature(query)
        found = set(self.buckets.get(signature, []))
        target = min(len(self.vectors), max(minimum * 10, int(np.ceil(len(self.vectors) * 0.25))))
        if len(found) >= target:
            return found

        # Resuelve colisiones inspeccionando primero buckets con menor
        # distancia de Hamming; amplía hasta tener suficientes candidatos.
        if signature not in self._neighbor_cache:
            self._neighbor_cache[signature] = [
                key for key, _ in sorted(
                    self.buckets.items(),
                    key=lambda item: ((item[0] ^ signature).bit_count(), item[0]),
                )
            ]
        for bucket_key in self._neighbor_cache[signature]:
            members = self.buckets[bucket_key]
            found.update(members)
            if len(found) >= target:
                break
        return found

