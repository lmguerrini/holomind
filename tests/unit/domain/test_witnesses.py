from __future__ import annotations

import hashlib
import json
from pathlib import Path

from holomind.domain import Assertion, Citation, Configuration, DigitalManifestation


def test_every_witness_loads_and_has_its_manifested_digest():
    directory = Path(__file__).resolve().parents[3] / "fixtures" / "domain"
    manifest = json.loads((directory / "WITNESSES.json").read_text())
    models = {
        "llull_ternary_chamber.json": Configuration,
        "assertion_high_noetic_low_historical.json": Assertion,
        "citation_byte_range.json": Citation,
        "manifestation_public_domain.json": DigitalManifestation,
    }
    # The two tracked expected projection documents are witnessed by digest and JSON well-formedness
    # only: they are contract document shapes, not domain records, so there is no model to validate
    # them against here.
    expected_only = {"expected/assertion_v1.json", "expected/source_reference_v1.json"}
    assert {entry["file"] for entry in manifest["witnesses"]} == set(models) | expected_only
    for entry in manifest["witnesses"]:
        payload = (directory / entry["file"]).read_bytes()
        assert hashlib.sha256(payload).hexdigest() == entry["sha256"]
        if entry["file"] in models:
            models[entry["file"]].model_validate_json(payload)
        else:
            json.loads(payload)
