"""Offline, fingerprinted embedding backends for passage retrieval."""

from __future__ import annotations

import hashlib
import math
import os
import re
import unicodedata
from pathlib import Path
from typing import Protocol

_DIMENSION = 384
_TOKEN = re.compile(r"\w+", re.UNICODE)


class EmbeddingBackend(Protocol):
    """A deterministic embedding backend whose vectors and fingerprint travel together."""

    @property
    def dimension(self) -> int: ...

    @property
    def fingerprint(self) -> str: ...

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]: ...


def _normalise(vector: list[float]) -> tuple[float, ...]:
    """L2-normalise ``vector``; a vector whose hashed features cancel to exactly zero (e.g. two tokens
    landing in the same bucket with opposite sign) has no direction to normalise, so it maps to the
    fixed unit vector with a single 1.0 at bucket 0 rather than returning the zero vector -- pgvector's
    HNSW index and exact scan both treat a zero vector as undefined for cosine distance."""
    length = math.sqrt(sum(value * value for value in vector))
    if length == 0.0:
        unit = [0.0] * len(vector)
        if unit:
            unit[0] = 1.0
        return tuple(unit)
    return tuple(value / length for value in vector)


class HashingBackend:
    """384-dimensional NFC/casefolded feature hashing for deterministic offline tests."""

    _ALGORITHM_VERSION = "hashing-nfc-casefold-word-sign-v1"

    @property
    def dimension(self) -> int:
        return _DIMENSION

    @property
    def fingerprint(self) -> str:
        material = f"{self._ALGORITHM_VERSION}|dim={self.dimension}".encode("ascii")
        return hashlib.sha256(material).hexdigest()

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        vectors: list[tuple[float, ...]] = []
        for text in texts:
            if not isinstance(text, str):
                raise TypeError("embedding text must be a string")
            vector = [0.0] * self.dimension
            normalised = unicodedata.normalize("NFC", text).casefold()
            for token in _TOKEN.findall(normalised) or ("<empty>",):
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                bucket = int.from_bytes(digest[:8], "big") % self.dimension
                vector[bucket] += 1.0 if digest[8] & 1 else -1.0
            vectors.append(_normalise(vector))
        return tuple(vectors)


class OnnxSentenceTransformerBackend:
    """A CPU-only SentenceTransformer loaded solely from a checked local ONNX snapshot."""

    def __init__(
        self,
        snapshot_dir: Path,
        *,
        model_id: str,
        revision: str,
        file_name: str = "onnx/model.onnx",
        provider: str = "CPUExecutionProvider",
    ) -> None:
        if provider != "CPUExecutionProvider":
            raise ValueError("only the CPU execution provider is permitted")
        self._snapshot_dir = Path(snapshot_dir)
        self._model_id = model_id
        self._revision = revision
        self._file_name = file_name
        self._provider = provider
        self._onnx_path = self._snapshot_dir / file_name
        self._tokenizer_path = self._snapshot_dir / "tokenizer.json"
        if not self._snapshot_dir.is_dir() or not self._onnx_path.is_file() or not self._tokenizer_path.is_file():
            raise FileNotFoundError("the local ONNX snapshot, model file, or tokenizer.json is absent")
        # Set before the intentionally lazy import: importing this module must not make the core depend on it.
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(
            str(self._snapshot_dir),
            device="cpu",
            backend="onnx",
            model_kwargs={"file_name": file_name, "provider": provider},
        )
        self._fingerprint = hashlib.sha256(
            "|".join(
                (
                    model_id,
                    revision,
                    hashlib.sha256(self._onnx_path.read_bytes()).hexdigest(),
                    hashlib.sha256(self._tokenizer_path.read_bytes()).hexdigest(),
                    "normalise=l2",
                    f"dim={_DIMENSION}",
                    provider,
                )
            ).encode("utf-8")
        ).hexdigest()

    @property
    def dimension(self) -> int:
        return _DIMENSION

    @property
    def fingerprint(self) -> str:
        return self._fingerprint

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        encoded = self._model.encode(list(texts), normalize_embeddings=False, show_progress_bar=False)
        vectors: list[tuple[float, ...]] = []
        for values in encoded:
            vector = [float(value) for value in values]
            if len(vector) != self.dimension:
                raise ValueError(f"ONNX backend returned dimension {len(vector)}, expected {self.dimension}")
            vectors.append(_normalise(vector))
        return tuple(vectors)
