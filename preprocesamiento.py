"""Limpieza y tokenización de metadatos según la guía de la Entrega 2."""

from __future__ import annotations

import re
import string
from collections.abc import Iterable, Mapping


_MISSING = re.compile(r"\b(?:unknown|not\s+set)\b", re.IGNORECASE)
_ISO_DATE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}(?:[Tt ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?)?\b"
)
_NUMERIC_X = re.compile(r"(?<=\d)[.,:;()\[\]{}]+(?=\d)|(?<=\d)[-](?=\d)")
_HARDWARE_HYPHEN = re.compile(r"(?<=\w)-(?=\w)")
_STRUCTURAL_PREFIXES = ("ESO ", "DET ", "INS ")
_CHECKSUM_KEYS = {"CHECKSUM", "DATASUM"}
_GRAMMATICAL_PUNCTUATION = "".join(ch for ch in string.punctuation if ch != "_")
_PUNCT_TRANSLATION = str.maketrans({ch: " " for ch in _GRAMMATICAL_PUNCTUATION})


def clean_key(key: str) -> str:
    """Quita prefijos estructurales, conservando el nombre de la llave."""
    result = key.strip().upper()
    changed = True
    while changed:
        changed = False
        for prefix in _STRUCTURAL_PREFIXES:
            if result.startswith(prefix):
                result = result[len(prefix):]
                changed = True
    return result


def _protect_codes(value: str) -> str:
    # 1.6x11 -> 1_6x11; CCD57-10IE -> CCD57_10IE.
    value = _NUMERIC_X.sub("_", value)
    return _HARDWARE_HYPHEN.sub("_", value)


def tokenize_header(header: Mapping[str, object]) -> list[str]:
    """Aplica en orden las reglas de la guía a un header FITS."""
    pieces: list[str] = []
    for raw_key, raw_value in header.items():
        key = str(raw_key).strip()
        if not key or key.upper() in _CHECKSUM_KEYS or key.upper().endswith((" CHECKSUM", " DATASUM")):
            continue
        if raw_value is None:
            continue

        key_text = clean_key(key)
        value_text = str(raw_value).strip()
        value_text = _MISSING.sub(" ", value_text)
        value_text = _ISO_DATE.sub(" ", value_text)
        if not value_text.strip():
            continue

        value_text = _protect_codes(value_text)
        combined = f"{key_text} {value_text}"
        combined = _MISSING.sub(" ", combined)
        combined = _ISO_DATE.sub(" ", combined)
        combined = combined.translate(_PUNCT_TRANSLATION)
        tokens = combined.lower().split()
        # If a query contains a structural prefix word, it is removed by the
        # same rule used for header keys. Prefixes never stand alone as values.
        pieces.extend(token for token in tokens if token not in {"eso", "det", "ins"})
    return pieces


def semantic_text(header: Mapping[str, object]) -> str:
    return " ".join(tokenize_header(header))


def tokenize_query(query: str) -> list[str]:
    query = _MISSING.sub(" ", query)
    query = _ISO_DATE.sub(" ", query)
    query = _protect_codes(query)
    query = query.translate(_PUNCT_TRANSLATION)
    return [token for token in query.lower().split() if token not in {"eso", "det", "ins"}]
