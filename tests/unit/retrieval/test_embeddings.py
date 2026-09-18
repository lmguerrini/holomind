"""Offline embedding backends are deterministic and never fetch a snapshot."""

from __future__ import annotations

import os
import sys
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


def test_hashing_backend_maps_cancelling_tokens_to_a_fixed_unit_vector() -> None:
    """Two tokens hashed into the same bucket with opposite sign cancel to the zero vector before
    normalisation; the fixed unit vector at bucket 0 keeps the backend's output unit-norm rather than
    handing pgvector's cosine distance an undefined direction."""
    backend = HashingBackend()
    (vector,) = backend.embed(("w25 w35",))
    assert sum(value * value for value in vector) == pytest.approx(1.0)
    assert vector[0] == pytest.approx(1.0)
    assert all(value == pytest.approx(0.0) for value in vector[1:])


def test_onnx_backend_refuses_an_absent_snapshot(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        OnnxSentenceTransformerBackend(tmp_path / "missing", model_id="fixture", revision="fixture")


def test_onnx_backend_refuses_a_non_cpu_provider_before_importing_sentence_transformers(
    tmp_path: Path, monkeypatch
) -> None:
    snapshot = tmp_path / "snapshot"
    (snapshot / "onnx").mkdir(parents=True)
    (snapshot / "onnx" / "model.onnx").write_bytes(b"")
    (snapshot / "tokenizer.json").write_text("{}", encoding="utf-8")
    monkeypatch.delitem(sys.modules, "sentence_transformers", raising=False)
    with pytest.raises(ValueError, match="only the CPU execution provider is permitted"):
        OnnxSentenceTransformerBackend(
            snapshot, model_id="fixture", revision="fixture", provider="CUDAExecutionProvider"
        )
    assert "sentence_transformers" not in sys.modules


@pytest.mark.skipif(
    os.environ.get("HOLOMIND_EMBEDDING_SNAPSHOT") is None,
    reason="local ONNX snapshot is not configured",
)
def test_onnx_backend_uses_the_configured_snapshot_offline() -> None:
    # If the environment is set, construction is intentionally not guarded: a bad cache must fail.
    os.environ.pop("HF_HUB_OFFLINE", None)
    os.environ.pop("TRANSFORMERS_OFFLINE", None)
    snapshot = Path(os.environ["HOLOMIND_EMBEDDING_SNAPSHOT"])
    backend = OnnxSentenceTransformerBackend(
        snapshot,
        model_id="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        revision="local",
    )
    assert os.environ["HF_HUB_OFFLINE"] == "1"
    assert os.environ["TRANSFORMERS_OFFLINE"] == "1"
    second = OnnxSentenceTransformerBackend(
        snapshot,
        model_id="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        revision="local",
    )
    assert backend.fingerprint == second.fingerprint
    assert backend._provider == "CPUExecutionProvider"
    (vector,) = backend.embed(("synthetic offline retrieval check",))
    assert len(vector) == 384
    assert sum(value * value for value in vector) == pytest.approx(1.0)
