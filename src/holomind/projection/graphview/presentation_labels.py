"""Presentation labels derived from canonical registry fields."""

from __future__ import annotations

import re
from typing import Any


def meaning_head(text: str | None) -> str | None:
    if not isinstance(text, str):
        return None
    head = text
    while True:
        reduced = re.sub(r"\([^()]*\)", "", head)
        if reduced == head:
            break
        head = reduced
    head = re.split(r"[:,.]", head, maxsplit=1)[0]
    head = " ".join(head.split())
    return head if 1 <= len(head) <= 32 else None


def identifier_words(segment: str) -> str:
    return " ".join(segment.replace("-", " ").replace("_", " ").split())


def entity_presentation(entity_id: str, registries: Any) -> dict | None:
    segments = entity_id.split(".")
    if registries is None or len(segments) < 2:
        return None

    registry_name = {
        "primitive": "primitives",
        "operator": "operators",
        "topology": "topologies",
    }.get(segments[1])
    if registry_name is None:
        return None

    registry = getattr(registries, registry_name, None)
    if registry is None:
        return None
    try:
        record = registry.by_id(entity_id)
    except (AttributeError, KeyError):
        return None

    last = segments[-1]
    if segments[1] == "primitive":
        name = meaning_head(record.meaning)
        symbol = record.symbol.strip() if isinstance(record.symbol, str) else ""
        if name and symbol and symbol != name:
            label = f"{symbol} · {name}"
            derivation = "registry_symbol_and_meaning"
        elif name:
            label = name
            derivation = "registry_meaning"
        elif symbol:
            label = f"{symbol} · {last}"
            derivation = "registry_symbol_and_identifier"
        else:
            label = identifier_words(last)
            derivation = "registry_identifier_words"
    elif segments[1] == "operator":
        historical = record.historical_operator
        if (
            isinstance(historical, str)
            and 1 <= len(historical.strip()) <= 32
            and not any(mark in historical for mark in ".:;,")
        ):
            label = historical.strip()
            derivation = "registry_historical_operator"
        else:
            label = identifier_words(last)
            derivation = "registry_identifier_words"
    else:
        label = identifier_words(last)
        derivation = "registry_identifier_words"

    return {
        "label": label,
        "derivation": derivation,
        "canonical_key": entity_id,
    }


def family_presentation(family: str) -> dict:
    return {
        "label": f"Registro {family}",
        "derivation": "registry_family_key",
        "canonical_key": "system:" + family,
    }
