"""Semantic-layer registry records; they only describe canonical terms."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from ._base import CanonicalRecord
from .identity import SAFE_INTEGER_MAX, CanonicalId
from .internal_vocabularies import TopologyKind
from .vocabularies import GraphNodeKind


class SemanticEntity(CanonicalRecord):
    id: CanonicalId
    name: str
    aliases: tuple[str, ...] = ()
    layer: Literal["semantic"] = "semantic"
    kind: GraphNodeKind
    description: str | None = None


class Concept(SemanticEntity):
    pass


class Symbol(SemanticEntity):
    pass


class Primitive(SemanticEntity):
    pass


class Operator(SemanticEntity):
    pass


class Topology(SemanticEntity):
    topology_kind: TopologyKind
    deferred: bool = False

    @model_validator(mode="after")
    def compression_is_deferred(self) -> Topology:
        if self.topology_kind == "SymbolicCompression" and not self.deferred:
            raise ValueError("SymbolicCompression is defined but deferred")
        return self


class Lens(SemanticEntity):
    pass


class Ratio(SemanticEntity):
    # Both ratio terms are positive by design: a ratio's sign, if meaningful, belongs to whatever it
    # scales, not to the ratio itself, and zero is never a valid denominator or numerator.
    numerator: int = Field(gt=0, le=SAFE_INTEGER_MAX)
    denominator: int = Field(gt=0, le=SAFE_INTEGER_MAX)


class State(SemanticEntity):
    pass


class Domain(SemanticEntity):
    pass
