"""Synthetic examples for registry presentation labels."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

SRC = Path(__file__).resolve().parents[3] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from holomind.projection.graphview.presentation_labels import (
    entity_presentation,
    family_presentation,
    identifier_words,
    meaning_head,
)


class Registry:
    def __init__(self, records: dict):
        self.records = records

    def by_id(self, entity_id: str):
        return self.records[entity_id]


def test_synthetic_entity_examples():
    registries = SimpleNamespace(
        primitives=Registry({
            "hm.primitive.demo.set_a.x": SimpleNamespace(
                symbol="X", meaning="Xenon (Example): an invented primitive."),
            "hm.primitive.demo.set_a.y": SimpleNamespace(
                symbol="", meaning="the divided (broken) line: invented."),
            "hm.primitive.demo.set_a.q": SimpleNamespace(
                symbol="Q",
                meaning="An invented first clause that is longer than thirty-two characters: detail."),
            "hm.primitive.demo.set_a.r": SimpleNamespace(
                symbol="R", meaning="R."),
        }),
        operators=Registry({
            "hm.operator.demo.set_b.z": SimpleNamespace(
                historical_operator="concordia"),
            "hm.operator.demo.set_b.generate-pairs": SimpleNamespace(
                historical_operator="the art of pairing invented letters."),
        }),
        topologies=Registry({
            "hm.topology.demo-rotating-wheel": SimpleNamespace(),
        }),
    )
    examples = (
        ("hm.primitive.demo.set_a.x", "X · Xenon",
         "registry_symbol_and_meaning"),
        ("hm.primitive.demo.set_a.y", "the divided line",
         "registry_meaning"),
        ("hm.primitive.demo.set_a.q", "Q · q",
         "registry_symbol_and_identifier"),
        ("hm.primitive.demo.set_a.r", "R",
         "registry_meaning"),
        ("hm.operator.demo.set_b.z", "concordia",
         "registry_historical_operator"),
        ("hm.operator.demo.set_b.generate-pairs", "generate pairs",
         "registry_identifier_words"),
        ("hm.topology.demo-rotating-wheel", "demo rotating wheel",
         "registry_identifier_words"),
    )
    for entity_id, label, derivation in examples:
        assert entity_presentation(entity_id, registries) == {
            "label": label,
            "derivation": derivation,
            "canonical_key": entity_id,
        }

    assert entity_presentation("hm.primitive.demo.set_a.absent", registries) is None
    assert entity_presentation("hm.primitive.demo.set_a.x", None) is None
    assert entity_presentation(
        "hm.primitive.demo.set_a.x", SimpleNamespace()) is None
    assert entity_presentation("hm.assertion.demo.x", registries) is None


def test_synthetic_family_example():
    assert family_presentation("demo.set_a") == {
        "label": "Registro demo.set_a",
        "derivation": "registry_family_key",
        "canonical_key": "system:demo.set_a",
    }


def test_text_helpers():
    assert meaning_head(" Xenon (Example): an invented primitive.") == "Xenon"
    assert meaning_head("the divided (broken) line: invented.") == "the divided line"
    assert meaning_head("R.") == "R"
    assert meaning_head("(only a parenthesised group)") is None
    assert meaning_head("x" * 33) is None
    assert identifier_words(" generate--pairs_more ") == "generate pairs more"


def test_meaning_head_removes_parentheses_before_punctuation():
    assert meaning_head("circle (Latin: circulus): form") == "circle"
    assert meaning_head(None) is None


def test_missing_primitive_meaning_and_symbol_use_fallbacks():
    from types import SimpleNamespace
    from holomind.projection.graphview.presentation_labels import entity_presentation

    class PrimitiveRegistry:
        def by_id(self, _identifier):
            return SimpleNamespace(meaning=None, symbol=None)

    registries = SimpleNamespace(primitives=PrimitiveRegistry())
    assert entity_presentation("hm.primitive.circle", registries) == {
        "label": "circle",
        "derivation": "registry_identifier_words",
        "canonical_key": "hm.primitive.circle",
    }


def test_meaning_head_removes_nested_parentheses():
    from holomind.projection.graphview.presentation_labels import meaning_head

    assert meaning_head("circle (Latin (late): circulus): form") == "circle"
