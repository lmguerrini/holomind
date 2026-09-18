"""Offline embedding backends are deterministic and never fetch a snapshot."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from holomind.retrieval.embeddings import HashingBackend, OnnxSentenceTransformerBackend


def test_hashing_backend_is_deterministic_and_l2_normalised() -> None:
    backend = HashingBackend()
    first = backend.embed(("A synthetic retrieval witness",))
    second = backend.embed(("A synthetic retrieval witness",))
    assert first == second
    assert backend.dimension == 384
    assert len(backend.fingerprint) == 64
    assert sum(value * value for value in first[0]) == pytest.approx(1.0)


def test_onnx_backend_refuses_an_absent_snapshot(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        OnnxSentenceTransformerBackend(tmp_path / "missing", model_id="fixture", revision="fixture")


@pytest.mark.skipif(
    os.environ.get("HOLOMIND_EMBEDDING_SNAPSHOT") is None,
    reason="local ONNX snapshot is not configured",
)
def test_onnx_backend_uses_the_configured_snapshot_offline() -> None:
    # If the environment is set, construction is intentionally not guarded: a bad cache must fail.
    snapshot = Path(os.environ["HOLOMIND_EMBEDDING_SNAPSHOT"])
    backend = OnnxSentenceTransformerBackend(
        snapshot,
        model_id="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        revision="local",
    )
    (vector,) = backend.embed(("synthetic offline retrieval check",))
    assert len(vector) == 384
    assert sum(value * value for value in vector) == pytest.approx(1.0)
