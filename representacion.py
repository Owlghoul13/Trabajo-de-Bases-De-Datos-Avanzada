"""Vectores TF-IDF manuales y representación densa LSI."""

from __future__ import annotations

import math
from collections import Counter
from typing import Sequence

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import svds


class Representacion:
    def __init__(self, documentos: Sequence[Sequence[str]], rango_lsi: int = 100):
        self.documentos = [list(tokens) for tokens in documentos]
        self.vocabulario = sorted({term for doc in self.documentos for term in doc})
        self.indice = {term: i for i, term in enumerate(self.vocabulario)}
        n_docs = len(self.documentos)
        n_terms = len(self.vocabulario)

        df = Counter(term for doc in self.documentos for term in set(doc))
        self.idf = np.array(
            [math.log((n_docs + 1) / (df[term] + 1)) + 1.0 for term in self.vocabulario],
            dtype=np.float64,
        )
        rows: list[int] = []
        cols: list[int] = []
        values: list[float] = []
        for doc_index, tokens in enumerate(self.documentos):
            if not tokens:
                continue
            counts = Counter(self.indice[t] for t in tokens if t in self.indice)
            for term_index, count in counts.items():
                rows.append(doc_index)
                cols.append(term_index)
                values.append((count / len(tokens)) * self.idf[term_index])

        matrix = csr_matrix((values, (rows, cols)), shape=(n_docs, n_terms), dtype=np.float64)
        self.tfidf = self._normalize_rows(matrix.toarray())
        self.lsi_terms = np.zeros((n_terms, 0), dtype=np.float64)
        self.lsi = np.zeros((n_docs, 0), dtype=np.float64)

        min_dim = min(self.tfidf.shape) if self.tfidf.ndim == 2 else 0
        rank = min(max(1, int(rango_lsi)), max(0, min_dim - 1))
        if rank > 0:
            # svds entrega valores en orden ascendente: se ordenan y la
            # proyección documentos/consultas se construye manualmente. La
            # inicialización fija hace reproducibles las proyecciones y LSH.
            initial_vector = np.random.default_rng(26).standard_normal(min_dim)
            u, singular, vt = svds(
                csr_matrix(self.tfidf), k=rank, which="LM", v0=initial_vector
            )
            order = np.argsort(singular)[::-1]
            u, singular, vt = u[:, order], singular[order], vt[order, :]
            # El signo de cada vector singular es arbitrario; se canoniza
            # para que los hiperplanos de LSH reciban siempre la misma base.
            for component in range(rank):
                anchor = int(np.argmax(np.abs(vt[component])))
                if vt[component, anchor] < 0:
                    vt[component, :] *= -1
                    u[:, component] *= -1
            self.lsi_terms = vt.T
            self.lsi = self._normalize_rows(u * singular)

    @staticmethod
    def _normalize_rows(matrix: np.ndarray) -> np.ndarray:
        if matrix.size == 0:
            return matrix
        norms = np.linalg.norm(matrix, axis=1)
        return np.divide(matrix, norms[:, None], out=np.zeros_like(matrix), where=norms[:, None] != 0)

    def consulta(self, tokens: Sequence[str], modelo: str) -> np.ndarray:
        vector = np.zeros(len(self.vocabulario), dtype=np.float64)
        if tokens:
            counts = Counter(self.indice[t] for t in tokens if t in self.indice)
            for term_index, count in counts.items():
                vector[term_index] = (count / len(tokens)) * self.idf[term_index]
        vector = self._normalize_rows(vector.reshape(1, -1))[0]
        if modelo == "tfidf" or self.lsi_terms.shape[1] == 0:
            return vector
        projected = vector @ self.lsi_terms
        norm = np.linalg.norm(projected)
        return projected / norm if norm else projected

    def matriz(self, modelo: str) -> np.ndarray:
        return self.tfidf if modelo == "tfidf" or self.lsi.shape[1] == 0 else self.lsi

