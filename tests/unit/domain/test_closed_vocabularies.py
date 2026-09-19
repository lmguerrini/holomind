"""Reflective coverage over every closed vocabulary, pattern, and safe integer a record carries.

Three explicit, complete manifests anchor this module. ``EXPECTED_LITERAL_FIELDS`` lists every
Literal-typed field of every record and sub-record in ``holomind.domain`` against the named vocabulary
constant its members must equal. ``EXPECTED_PATTERN_FIELDS`` lists every field typed ``CanonicalId``,
``Rfc3339``, ``Sha256``, ``SafeUrlOrId``, ``IsoDateOrDatetime`` or ``Semver`` (directly, or as a
``tuple[..., ...]`` element) against that alias. ``EXPECTED_INTEGER_FIELDS`` lists every ``int``-typed
field. All three are checked for completeness in both directions against what reflection actually finds,
so a field silently widened away from its Literal, pattern, or safe-integer type, or a new field the
manifest never learned about, fails a test here rather than dropping out of coverage; every manifested
vocabulary field is also refused with an out-of-vocabulary value, a real member with its case flipped,
and a padded member, with no vocabulary skipped. It also proves every record is frozen and strict, that
shared-vocabulary-named fields track the generated vocabulary they are named after, and that the internal
lifecycle/selection vocabularies keep no third answer while the genuinely-undetermined ones do.
"""

from __future__ import annotations

import importlib
import json
import pkgutil
import types
import typing
from pathlib import Path

import pytest
from pydantic import StringConstraints, TypeAdapter, ValidationError

import holomind.domain as domain_pkg
from holomind.domain import (
    ArtifactSpecification,
    Assertion,
    Author,
    Citation,
    Claim,
    CommunitySummary,
    Concept,
    Configuration,
    CorpusRevision,
    Correspondence,
    CreativeMapping,
    DerivedArtifact,
    Diagram,
    DigitalManifestation,
    DistillationRun,
    Domain,
    Edition,
    EmbeddingRecord,
    EpistemicAxes,
    Figure,
    GraphSnapshot,
    HierarchicalSummary,
    HolographicPath,
    Interpretation,
    LearningPath,
    Lens,
    LensExecutionPlan,
    NodeFacetBundle,
    Operator,
    Participant,
    Passage,
    Predicate,
    Primitive,
    ProjectionEvent,
    Provenance,
    Ratio,
    ReviewDecision,
    Source,
    SpecificationRecord,
    State,
    Symbol,
    Temporal,
    TopicCandidate,
    Topology,
    Tradition,
    Transformation,
    Translation,
    TranslationSegment,
    Work,
)
from holomind.domain import application as application_module
from holomind.domain import internal_vocabularies as internal_vocabularies_module
from holomind.domain import vocabularies as vocabularies_module
from holomind.domain._base import CanonicalRecord
from holomind.domain.contracts import AssertionDocument, TemporalDocument
from holomind.domain.documentary import HumanAnchor
from holomind.domain.identity import SAFE_INTEGER_MAX
from holomind.domain.internal_vocabularies import (
    CANDIDATE_DISPOSITION,
    CONFIGURATION_KIND,
    ENTITY_LAYER,
    MANIFESTATION_FORMAT,
    PARTICIPANT_ROLE,
    PROJECTION_KIND,
    TRANSFORM_KIND,
    TRANSLATION_SEGMENT_STATUS,
    VISIBILITY,
)
from holomind.domain.semantic import SemanticEntity
from holomind.domain.vocabularies import (
    IDENTIFIER_PATTERN,
    ISO_DATE_OR_DATETIME_PATTERN,
    RFC3339_DATETIME_PATTERN,
    SAFE_URL_OR_ID_PATTERN,
    SEMVER_PATTERN,
    SHA256_PATTERN,
    SHARED_VOCABULARIES,
)

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "domain"
DIGEST = "0" * 64
RECORDED_AT = "2026-01-01T00:00:00Z"


def _domain_records() -> list[type[CanonicalRecord]]:
    for _, name, _ in pkgutil.iter_modules(domain_pkg.__path__, domain_pkg.__name__ + "."):
        importlib.import_module(name)

    def walk(cls: type, seen: set[type]) -> set[type]:
        for subclass in cls.__subclasses__():
            if subclass not in seen:
                seen.add(subclass)
                walk(subclass, seen)
        return seen

    # The manifest is exhaustive for the canonical domain model only: a record another package derives
    # from the same base (the mathesis registry records, most concretely) is that package's own concern,
    # whatever import order happened to register it before this module was collected.
    return sorted(
        (cls for cls in walk(CanonicalRecord, set()) if cls.__module__.startswith(domain_pkg.__name__ + ".")),
        key=lambda cls: (cls.__module__, cls.__name__),
    )


# A union written with the ``X | None`` PEP 604 syntax carries origin ``types.UnionType``, not
# ``typing.Union``, whenever every member is a plain class rather than a typing special form (a
# widening mutant that replaces a named alias with bare ``str`` produces exactly this shape); the
# reflection helpers below treat the two origins identically so such a mutant is still visible to them.
_UNION_ORIGINS = (typing.Union, types.UnionType)


def _literal_args(annotation: object) -> tuple[object, ...] | None:
    origin = typing.get_origin(annotation)
    if origin is typing.Literal:
        return typing.get_args(annotation)
    if origin in _UNION_ORIGINS:
        for arg in typing.get_args(annotation):
            if typing.get_origin(arg) is typing.Literal:
                return typing.get_args(arg)
    return None


def _literal_fields(cls: type[CanonicalRecord]) -> dict[str, tuple[object, ...]]:
    hints = typing.get_type_hints(cls, include_extras=False)
    fields = {}
    for field_name in cls.model_fields:
        members = _literal_args(hints.get(field_name))
        if members is not None:
            fields[field_name] = members
    return fields


def _pattern_of(annotation: object) -> str | None:
    """Return a field's ``StringConstraints`` pattern, unwrapping ``Optional[...]`` and ``tuple[..., ...]``.

    A ``tuple[CanonicalId, ...]`` field carries its pattern on the tuple's element type, not on the
    tuple itself, so the element type is unwrapped the same way an ``Optional`` union is.
    """
    origin = typing.get_origin(annotation)
    if origin in _UNION_ORIGINS:
        for arg in typing.get_args(annotation):
            pattern = _pattern_of(arg)
            if pattern is not None:
                return pattern
        return None
    if origin is tuple:
        args = typing.get_args(annotation)
        if args:
            return _pattern_of(args[0])
        return None
    for metadatum in getattr(annotation, "__metadata__", ()):
        if isinstance(metadatum, StringConstraints) and metadatum.pattern:
            return metadatum.pattern
    return None


def _pattern_fields(cls: type[CanonicalRecord]) -> dict[str, str]:
    hints = typing.get_type_hints(cls, include_extras=True)
    fields = {}
    for field_name in cls.model_fields:
        pattern = _pattern_of(hints.get(field_name))
        if pattern is not None:
            fields[field_name] = pattern
    return fields


def _integer_fields(cls: type[CanonicalRecord]) -> dict[str, object]:
    """Every field of ``cls`` whose annotation is ``int`` or ``int | None``, mapped to its ``FieldInfo``.

    Classified from ``typing.get_type_hints(..., include_extras=False)``, which strips an ``Annotated``
    wrapper such as ``NonNegativeSafeInt`` down to plain ``int`` (``FieldInfo.annotation`` keeps the
    wrapper, which would otherwise hide a field behind ``Annotated[int, ...] | None``).
    """
    hints = typing.get_type_hints(cls, include_extras=False)
    fields = {}
    for field_name, field_info in cls.model_fields.items():
        annotation = hints.get(field_name)
        if annotation is int:
            fields[field_name] = field_info
            continue
        if typing.get_origin(annotation) in _UNION_ORIGINS and int in typing.get_args(annotation):
            fields[field_name] = field_info
    return fields


def _minimal_instances() -> dict[str, CanonicalRecord]:
    """One valid instance per ``CanonicalRecord`` subclass: witnesses where they exist, else a
    minimal hand-built instance."""
    return {
        "ArtifactSpecification": ArtifactSpecification(
            spec_id="hm.spec.synthetic-01",
            project_id="indras_pearls",
            document_digest=DIGEST,
            derivation_key=DIGEST,
        ),
        "CreativeMapping": CreativeMapping(
            id="hm.mapping.synthetic-01", source_id="hm.term.a", target_id="hm.term.b"
        ),
        "GraphSnapshot": GraphSnapshot(
            id="hm.snapshot.synthetic-01", document_digest=DIGEST, derivation_key=DIGEST
        ),
        "HolographicPath": HolographicPath(id="hm.path.synthetic-01", node_ids=("hm.node.a", "hm.node.b")),
        "LearningPath": LearningPath(id="hm.learning-path.synthetic-01", step_ids=("hm.step.a",)),
        "LensExecutionPlan": LensExecutionPlan(
            id="hm.plan.synthetic-01",
            lens_ids=("hm.lens.synthetic-01",),
            input_ids=("hm.input.a",),
            mode="NOETIC_PERENNIAL",
        ),
        "NodeFacetBundle": NodeFacetBundle(
            id="hm.bundle.synthetic-01", node_id="hm.node.a", facet_ids=("hm.facet.a",)
        ),
        "CommunitySummary": CommunitySummary(
            id="hm.summary.synthetic-01",
            member_ids=("hm.term.a", "hm.term.b"),
            summary="Synthetic summary.",
            derivation_key=DIGEST,
        ),
        "CorpusRevision": CorpusRevision(
            id="hm.revision.synthetic-01", content_digest=DIGEST, recorded_at=RECORDED_AT
        ),
        "DerivedArtifact": DerivedArtifact(
            id="hm.artifact.synthetic-01",
            parent_digests=(DIGEST,),
            transform_kind="acquisition",
            transform_version="1.0.0",
            derivation_key=DIGEST,
            artifact_content_hash=DIGEST,
        ),
        "DistillationRun": DistillationRun(
            id="hm.run.synthetic-01", derivation_key=DIGEST, recorded_at=RECORDED_AT
        ),
        "EmbeddingRecord": EmbeddingRecord(
            id="hm.embedding.synthetic-01",
            subject_id="hm.term.a",
            model_fingerprint="synthetic-model",
            dimension=8,
            derivation_key=DIGEST,
        ),
        "HierarchicalSummary": HierarchicalSummary(
            id="hm.hsummary.synthetic-01", summary="Synthetic summary.", derivation_key=DIGEST
        ),
        "ProjectionEvent": ProjectionEvent(
            id="hm.projection.synthetic-01",
            source_id="hm.snapshot.synthetic-01",
            projection_kind="graph_snapshot",
            derivation_key=DIGEST,
            recorded_at=RECORDED_AT,
        ),
        "TopicCandidate": TopicCandidate(
            id="hm.topic.synthetic-01",
            label="Synthetic topic",
            member_ids=("hm.term.a",),
            derivation_key=DIGEST,
        ),
        "Author": Author(id="hm.author.synthetic-01", name="Synthetic Author"),
        "Citation": Citation.model_validate_json((FIXTURES / "citation_byte_range.json").read_bytes()),
        "Diagram": Diagram(
            id="hm.diagram.synthetic-01",
            manifestation_id="hm.manifestation.synthetic-01",
            name="Synthetic Diagram",
        ),
        "DigitalManifestation": DigitalManifestation.model_validate_json(
            (FIXTURES / "manifestation_public_domain.json").read_bytes()
        ),
        "Edition": Edition(
            id="hm.edition.synthetic-01", work_id="hm.work.synthetic-01", name="Synthetic Edition"
        ),
        "Figure": Figure(
            id="hm.figure.synthetic-01",
            manifestation_id="hm.manifestation.synthetic-01",
            name="Synthetic Figure",
        ),
        "Passage": Passage(
            id="hm.passage.synthetic-01",
            manifestation_id="hm.manifestation.synthetic-01",
            extraction_revision="1",
            content_digest=DIGEST,
            start_byte=0,
            end_byte=1,
            language="en",
        ),
        "Source": Source(
            id="hm.source.synthetic-01", work_id="hm.work.synthetic-01", edition_id="hm.edition.synthetic-01"
        ),
        "Tradition": Tradition(id="hm.tradition.synthetic-01", name="Synthetic Tradition"),
        "Translation": Translation(
            id="hm.translation.synthetic-01", passage_id="hm.passage.synthetic-01", language="en"
        ),
        "TranslationSegment": TranslationSegment(
            id="hm.segment.synthetic-01",
            translation_id="hm.translation.synthetic-01",
            revision=1,
            text="Synthetic segment.",
            status="reviewed_bridge",
        ),
        "Work": Work(id="hm.work.synthetic-01", name="Synthetic Work"),
        "HumanAnchor": HumanAnchor(page="1"),
        "Assertion": Assertion.model_validate_json(
            (FIXTURES / "assertion_high_noetic_low_historical.json").read_bytes()
        ),
        "AssertionDocument": AssertionDocument(
            id="hm.assertion.synthetic-document-01",
            statement="A synthetic contract document.",
            claim_type="interpretive",
            grounding_mode="symbolic_analogical",
            reading_layer="literal_textual",
            epistemic_axes=EpistemicAxes(
                historical_evidence="UNKNOWN",
                noetic_authority="UNKNOWN",
                perennial_resonance="UNKNOWN",
                symbolic_resonance="UNKNOWN",
                lens_relevance="UNKNOWN",
                creative_potential="UNKNOWN",
            ),
            evidence=(),
            interpretation_boundary="Synthetic contract document only.",
            status="candidate",
            noetic_facet="NOT_APPLICABLE",
            # Every null-refused key, top-level and nested, is given a real value: model_dump_json()
            # always renders an unset optional key as an explicit null, which the null-refusal
            # validators would otherwise refuse regardless of whatever single field a manifest-driven
            # test means to mutate.
            temporal=TemporalDocument(
                valid_from="2026-01-01T00:00:00Z",
                valid_to="2026-12-31T00:00:00Z",
                temporal_answer="established",
            ),
            recorded_at=RECORDED_AT,
            supersedes="hm.assertion.synthetic-document-superseded-01",
        ),
        "TemporalDocument": TemporalDocument(
            valid_from="2026-01-01T00:00:00Z", valid_to="2026-12-31T00:00:00Z", temporal_answer="established"
        ),
        "Claim": Claim(id="hm.claim.synthetic-01", assertion_id="hm.assertion.synthetic-01"),
        "Configuration": Configuration.model_validate_json(
            (FIXTURES / "llull_ternary_chamber.json").read_bytes()
        ),
        "Correspondence": Correspondence(
            id="hm.correspondence.synthetic-01",
            members=("hm.term.a", "hm.term.b"),
            temporal_answer="established",
        ),
        "EpistemicAxes": EpistemicAxes(
            historical_evidence="HIGH",
            noetic_authority="HIGH",
            perennial_resonance="HIGH",
            symbolic_resonance="HIGH",
            lens_relevance="HIGH",
            creative_potential="HIGH",
        ),
        "Interpretation": Interpretation(
            id="hm.interpretation.synthetic-01",
            assertion_id="hm.assertion.synthetic-01",
            interpretation_boundary="Synthetic boundary.",
        ),
        "Participant": Participant(entity_id="hm.term.synthetic", role="subject"),
        "Predicate": Predicate(relation_family="combines_with", normalized_operator="synthetic-operator"),
        "Provenance": Provenance(),
        "ReviewDecision": ReviewDecision(
            id="hm.review.synthetic-01",
            candidate_id="hm.assertion.synthetic-01",
            decision="proposed",
            reviewer_id="hm.reviewer.synthetic",
            recorded_at=RECORDED_AT,
            temporal=Temporal(temporal_answer="established"),
            rationale="Synthetic review.",
        ),
        "SpecificationRecord": SpecificationRecord(
            id="hm.specification.synthetic-01", specification="Synthetic specification."
        ),
        "Temporal": Temporal(temporal_answer="established"),
        "Transformation": Transformation(
            id="hm.transformation.synthetic-01",
            inputs=("hm.source.a",),
            transform_kind="acquisition",
            transform_version="1.0.0",
            derivation_key=DIGEST,
        ),
        "Concept": Concept(id="hm.concept.synthetic-01", name="Synthetic Concept", kind="concept"),
        "Domain": Domain(id="hm.domain.synthetic-01", name="Synthetic Domain", kind="domain"),
        "Lens": Lens(id="hm.lens.synthetic-01", name="Synthetic Lens", kind="lens"),
        "Operator": Operator(id="hm.operator.synthetic-01", name="Synthetic Operator", kind="operator"),
        "Primitive": Primitive(id="hm.primitive.synthetic-01", name="Synthetic Primitive", kind="primitive"),
        "Ratio": Ratio(
            id="hm.ratio.synthetic-01", name="Synthetic Ratio", kind="ratio", numerator=3, denominator=2
        ),
        "State": State(id="hm.state.synthetic-01", name="Synthetic State", kind="state"),
        "Symbol": Symbol(id="hm.symbol.synthetic-01", name="Synthetic Symbol", kind="symbol"),
        "SemanticEntity": SemanticEntity(
            id="hm.entity.synthetic-01", name="Synthetic Entity", kind="concept"
        ),
        "Topology": Topology(
            id="hm.topology.synthetic-01",
            name="Synthetic Topology",
            kind="topology",
            topology_kind="RotatingWheel",
        ),
    }


DOMAIN_RECORDS = _domain_records()
INSTANCES = _minimal_instances()

ALIAS_PATTERNS: dict[str, str] = {
    "CanonicalId": IDENTIFIER_PATTERN,
    "Rfc3339": RFC3339_DATETIME_PATTERN,
    "Sha256": SHA256_PATTERN,
    "SafeUrlOrId": SAFE_URL_OR_ID_PATTERN,
    "IsoDateOrDatetime": ISO_DATE_OR_DATETIME_PATTERN,
    "Semver": SEMVER_PATTERN,
}

VOCABULARY_CONSTANTS: dict[str, tuple[object, ...]] = {}
for _module in (vocabularies_module, internal_vocabularies_module, application_module):
    for _attribute_name in dir(_module):
        _value = getattr(_module, _attribute_name)
        if _attribute_name.isupper() and isinstance(_value, tuple):
            VOCABULARY_CONSTANTS[_attribute_name] = _value

# (record class name, field name) -> vocabulary constant name. Covers every Literal-typed field of
# every record and sub-record in holomind.domain; completeness in both directions is enforced by
# test_reflected_literal_fields_match_the_expected_literal_manifest.
EXPECTED_LITERAL_FIELDS: dict[tuple[str, str], str] = {
    ("ArtifactSpecification", "project_id"): "PROJECT_ID",
    ("LensExecutionPlan", "mode"): "EPISTEMIC_MODE",
    ("LensExecutionPlan", "global_meta_topology"): "GLOBAL_META_TOPOLOGY",
    ("AssertionDocument", "claim_type"): "CLAIM_TYPE",
    ("AssertionDocument", "grounding_mode"): "GROUNDING_MODE",
    ("AssertionDocument", "reading_layer"): "READING_LAYER",
    ("AssertionDocument", "status"): "ASSERTION_STATUS",
    ("AssertionDocument", "noetic_facet"): "NOETIC_FACET",
    ("DerivedArtifact", "transform_kind"): "TRANSFORM_KIND",
    ("ProjectionEvent", "projection_kind"): "PROJECTION_KIND",
    ("Citation", "temporal_answer"): "TEMPORAL_ANSWER",
    ("Citation", "rights_class"): "RIGHTS_CLASS",
    ("Citation", "licence_id"): "LICENCE_ID",
    ("DigitalManifestation", "availability"): "AVAILABILITY",
    ("DigitalManifestation", "rights_class"): "RIGHTS_CLASS",
    ("DigitalManifestation", "licence_id"): "LICENCE_ID",
    ("DigitalManifestation", "format"): "MANIFESTATION_FORMAT",
    ("TranslationSegment", "status"): "TRANSLATION_SEGMENT_STATUS",
    ("TranslationSegment", "constitutional_authority_translation"): (
        "TRANSLATION_SEGMENT_CONSTITUTIONAL_AUTHORITY"
    ),
    ("Assertion", "claim_type"): "CLAIM_TYPE",
    ("Assertion", "reading_layer"): "READING_LAYER",
    ("Assertion", "grounding_mode"): "GROUNDING_MODE",
    ("Assertion", "noetic_facet"): "NOETIC_FACET",
    ("Assertion", "status"): "ASSERTION_STATUS",
    ("Assertion", "visibility"): "VISIBILITY",
    ("Assertion", "rights_class"): "RIGHTS_CLASS",
    ("Configuration", "claim_type"): "CLAIM_TYPE",
    ("Configuration", "reading_layer"): "READING_LAYER",
    ("Configuration", "grounding_mode"): "GROUNDING_MODE",
    ("Configuration", "noetic_facet"): "NOETIC_FACET",
    ("Configuration", "configuration_kind"): "CONFIGURATION_KIND",
    ("Configuration", "status"): "ASSERTION_STATUS",
    ("Configuration", "visibility"): "VISIBILITY",
    ("Configuration", "rights_class"): "RIGHTS_CLASS",
    ("Correspondence", "temporal_answer"): "TEMPORAL_ANSWER",
    ("EpistemicAxes", "historical_evidence"): "EPISTEMIC_AXIS_VALUE",
    ("EpistemicAxes", "noetic_authority"): "EPISTEMIC_AXIS_VALUE",
    ("EpistemicAxes", "perennial_resonance"): "EPISTEMIC_AXIS_VALUE",
    ("EpistemicAxes", "symbolic_resonance"): "EPISTEMIC_AXIS_VALUE",
    ("EpistemicAxes", "lens_relevance"): "EPISTEMIC_AXIS_VALUE",
    ("EpistemicAxes", "creative_potential"): "EPISTEMIC_AXIS_VALUE",
    ("Participant", "role"): "PARTICIPANT_ROLE",
    ("Predicate", "relation_family"): "GRAPH_RELATION_FAMILY",
    ("ReviewDecision", "decision"): "CANDIDATE_DISPOSITION",
    ("Temporal", "temporal_answer"): "TEMPORAL_ANSWER",
    ("TemporalDocument", "temporal_answer"): "TEMPORAL_ANSWER",
    ("Transformation", "transform_kind"): "TRANSFORM_KIND",
    ("Concept", "layer"): "SEMANTIC_ENTITY_LAYER",
    ("Concept", "kind"): "GRAPH_NODE_KIND",
    ("Domain", "layer"): "SEMANTIC_ENTITY_LAYER",
    ("Domain", "kind"): "GRAPH_NODE_KIND",
    ("Lens", "layer"): "SEMANTIC_ENTITY_LAYER",
    ("Lens", "kind"): "GRAPH_NODE_KIND",
    ("Operator", "layer"): "SEMANTIC_ENTITY_LAYER",
    ("Operator", "kind"): "GRAPH_NODE_KIND",
    ("Primitive", "layer"): "SEMANTIC_ENTITY_LAYER",
    ("Primitive", "kind"): "GRAPH_NODE_KIND",
    ("Ratio", "layer"): "SEMANTIC_ENTITY_LAYER",
    ("Ratio", "kind"): "GRAPH_NODE_KIND",
    ("SemanticEntity", "layer"): "SEMANTIC_ENTITY_LAYER",
    ("SemanticEntity", "kind"): "GRAPH_NODE_KIND",
    ("State", "layer"): "SEMANTIC_ENTITY_LAYER",
    ("State", "kind"): "GRAPH_NODE_KIND",
    ("Symbol", "layer"): "SEMANTIC_ENTITY_LAYER",
    ("Symbol", "kind"): "GRAPH_NODE_KIND",
    ("Topology", "layer"): "SEMANTIC_ENTITY_LAYER",
    ("Topology", "kind"): "GRAPH_NODE_KIND",
    ("Topology", "topology_kind"): "TOPOLOGY_KIND",
}

# (record class name, field name) -> pattern-typed alias name. Covers every field typed CanonicalId,
# Rfc3339, Sha256, SafeUrlOrId or IsoDateOrDatetime in holomind.domain; completeness in both directions
# is enforced by test_reflected_pattern_fields_match_the_expected_pattern_manifest.
EXPECTED_PATTERN_FIELDS: dict[tuple[str, str], str] = {
    ("ArtifactSpecification", "spec_id"): "CanonicalId",
    ("ArtifactSpecification", "document_digest"): "Sha256",
    ("ArtifactSpecification", "derivation_key"): "Sha256",
    ("CreativeMapping", "id"): "CanonicalId",
    ("CreativeMapping", "source_id"): "CanonicalId",
    ("CreativeMapping", "target_id"): "CanonicalId",
    ("GraphSnapshot", "id"): "CanonicalId",
    ("GraphSnapshot", "document_digest"): "Sha256",
    ("GraphSnapshot", "derivation_key"): "Sha256",
    ("HolographicPath", "id"): "CanonicalId",
    ("LearningPath", "id"): "CanonicalId",
    ("LensExecutionPlan", "id"): "CanonicalId",
    ("NodeFacetBundle", "id"): "CanonicalId",
    ("NodeFacetBundle", "node_id"): "CanonicalId",
    ("AssertionDocument", "id"): "CanonicalId",
    ("AssertionDocument", "recorded_at"): "Rfc3339",
    ("AssertionDocument", "supersedes"): "CanonicalId",
    ("CommunitySummary", "id"): "CanonicalId",
    ("CommunitySummary", "derivation_key"): "Sha256",
    ("CorpusRevision", "id"): "CanonicalId",
    ("CorpusRevision", "parent_revision_id"): "CanonicalId",
    ("CorpusRevision", "content_digest"): "Sha256",
    ("CorpusRevision", "recorded_at"): "Rfc3339",
    ("DerivedArtifact", "id"): "CanonicalId",
    ("DerivedArtifact", "derivation_key"): "Sha256",
    ("DerivedArtifact", "artifact_content_hash"): "Sha256",
    ("DistillationRun", "id"): "CanonicalId",
    ("DistillationRun", "derivation_key"): "Sha256",
    ("DistillationRun", "recorded_at"): "Rfc3339",
    ("EmbeddingRecord", "id"): "CanonicalId",
    ("EmbeddingRecord", "subject_id"): "CanonicalId",
    ("EmbeddingRecord", "derivation_key"): "Sha256",
    ("HierarchicalSummary", "id"): "CanonicalId",
    ("HierarchicalSummary", "parent_id"): "CanonicalId",
    ("HierarchicalSummary", "derivation_key"): "Sha256",
    ("ProjectionEvent", "id"): "CanonicalId",
    ("ProjectionEvent", "source_id"): "CanonicalId",
    ("ProjectionEvent", "derivation_key"): "Sha256",
    ("ProjectionEvent", "recorded_at"): "Rfc3339",
    ("TopicCandidate", "id"): "CanonicalId",
    ("TopicCandidate", "derivation_key"): "Sha256",
    ("Author", "id"): "CanonicalId",
    ("Citation", "id"): "CanonicalId",
    ("Citation", "manifestation_id"): "CanonicalId",
    ("Citation", "content_digest"): "Sha256",
    ("Citation", "translation_segment_id"): "CanonicalId",
    ("Citation", "valid_from"): "IsoDateOrDatetime",
    ("Citation", "valid_to"): "IsoDateOrDatetime",
    ("Citation", "recorded_at"): "Rfc3339",
    ("Citation", "rights_evidence"): "SafeUrlOrId",
    ("Diagram", "id"): "CanonicalId",
    ("Diagram", "manifestation_id"): "CanonicalId",
    ("DigitalManifestation", "id"): "CanonicalId",
    ("DigitalManifestation", "edition_id"): "CanonicalId",
    ("DigitalManifestation", "sha256"): "Sha256",
    ("DigitalManifestation", "storage_uri"): "SafeUrlOrId",
    ("DigitalManifestation", "rights_evidence"): "SafeUrlOrId",
    ("Edition", "id"): "CanonicalId",
    ("Edition", "work_id"): "CanonicalId",
    ("Figure", "id"): "CanonicalId",
    ("Figure", "manifestation_id"): "CanonicalId",
    ("Passage", "id"): "CanonicalId",
    ("Passage", "manifestation_id"): "CanonicalId",
    ("Passage", "content_digest"): "Sha256",
    ("Source", "id"): "CanonicalId",
    ("Source", "work_id"): "CanonicalId",
    ("Source", "edition_id"): "CanonicalId",
    ("Tradition", "id"): "CanonicalId",
    ("Translation", "id"): "CanonicalId",
    ("Translation", "passage_id"): "CanonicalId",
    ("TranslationSegment", "id"): "CanonicalId",
    ("TranslationSegment", "translation_id"): "CanonicalId",
    ("Work", "id"): "CanonicalId",
    ("Assertion", "id"): "CanonicalId",
    ("Assertion", "recorded_at"): "Rfc3339",
    ("Assertion", "supersedes"): "CanonicalId",
    ("Claim", "id"): "CanonicalId",
    ("Claim", "assertion_id"): "CanonicalId",
    ("Configuration", "id"): "CanonicalId",
    ("Configuration", "recorded_at"): "Rfc3339",
    ("Correspondence", "id"): "CanonicalId",
    ("Interpretation", "id"): "CanonicalId",
    ("Interpretation", "assertion_id"): "CanonicalId",
    ("Participant", "entity_id"): "CanonicalId",
    ("Provenance", "distillation_run_id"): "CanonicalId",
    ("Provenance", "reviewer_id"): "CanonicalId",
    ("Provenance", "derivation_key"): "Sha256",
    ("ReviewDecision", "id"): "CanonicalId",
    ("ReviewDecision", "candidate_id"): "CanonicalId",
    ("ReviewDecision", "reviewer_id"): "CanonicalId",
    ("ReviewDecision", "recorded_at"): "Rfc3339",
    ("SpecificationRecord", "id"): "CanonicalId",
    ("Temporal", "valid_from"): "IsoDateOrDatetime",
    ("Temporal", "valid_to"): "IsoDateOrDatetime",
    ("TemporalDocument", "valid_from"): "IsoDateOrDatetime",
    ("TemporalDocument", "valid_to"): "IsoDateOrDatetime",
    ("Transformation", "id"): "CanonicalId",
    ("Transformation", "derivation_key"): "Sha256",
    ("Concept", "id"): "CanonicalId",
    ("Domain", "id"): "CanonicalId",
    ("Lens", "id"): "CanonicalId",
    ("Operator", "id"): "CanonicalId",
    ("Primitive", "id"): "CanonicalId",
    ("Ratio", "id"): "CanonicalId",
    ("SemanticEntity", "id"): "CanonicalId",
    ("State", "id"): "CanonicalId",
    ("Symbol", "id"): "CanonicalId",
    ("Topology", "id"): "CanonicalId",
    # tuple[CanonicalId, ...] fields: the pattern lives on the tuple's element type.
    ("HolographicPath", "node_ids"): "CanonicalId",
    ("LearningPath", "step_ids"): "CanonicalId",
    ("LensExecutionPlan", "lens_ids"): "CanonicalId",
    ("LensExecutionPlan", "input_ids"): "CanonicalId",
    ("NodeFacetBundle", "facet_ids"): "CanonicalId",
    ("CommunitySummary", "member_ids"): "CanonicalId",
    ("TopicCandidate", "member_ids"): "CanonicalId",
    ("HierarchicalSummary", "child_ids"): "CanonicalId",
    ("Transformation", "inputs"): "CanonicalId",
    ("Correspondence", "members"): "CanonicalId",
    ("AssertionDocument", "evidence"): "CanonicalId",
    ("DerivedArtifact", "parent_digests"): "Sha256",
    ("DerivedArtifact", "transform_version"): "Semver",
    ("Transformation", "transform_version"): "Semver",
}

# (record class name, field name) -> (lower bound, upper bound) the field's own ``int`` type must admit.
# Covers every ``int``- or ``int | None``-typed field in ``holomind.domain``; completeness in both
# directions is enforced by test_reflected_integer_fields_match_the_expected_integer_manifest.
EXPECTED_INTEGER_FIELDS: frozenset[tuple[str, str]] = frozenset(
    {
        ("Passage", "start_byte"),
        ("Passage", "end_byte"),
        ("Citation", "start_byte"),
        ("Citation", "end_byte"),
        ("TranslationSegment", "revision"),
        ("Participant", "position"),
        ("Ratio", "numerator"),
        ("Ratio", "denominator"),
        ("EmbeddingRecord", "dimension"),
    }
)

# record class name -> the field names ``model_fields[name].is_required()`` reports for it. Covers
# every ``CanonicalRecord`` subclass in ``holomind.domain``; completeness in both directions is
# enforced by test_reflected_required_fields_match_the_expected_required_manifest.
EXPECTED_REQUIRED_FIELDS: dict[str, frozenset[str]] = {
    "ArtifactSpecification": frozenset({"derivation_key", "document_digest", "project_id", "spec_id"}),
    "Assertion": frozenset(
        {
            "axes",
            "claim_type",
            "grounding_mode",
            "id",
            "interpretation_boundary",
            "participants",
            "predicate",
            "provenance",
            "public_export_allowed",
            "reading_layer",
            "recorded_at",
            "rights_class",
            "statement",
            "status",
            "temporal",
            "visibility",
        }
    ),
    "AssertionDocument": frozenset(
        {
            "claim_type",
            "epistemic_axes",
            "evidence",
            "grounding_mode",
            "id",
            "interpretation_boundary",
            "statement",
        }
    ),
    "Author": frozenset({"id", "name"}),
    "Citation": frozenset(
        {
            "content_digest",
            "edition",
            "end_byte",
            "id",
            "language",
            "manifestation_id",
            "quoted_text",
            "recorded_at",
            "start_byte",
            "temporal_answer",
            "work",
        }
    ),
    "Claim": frozenset({"assertion_id", "id"}),
    "CommunitySummary": frozenset({"derivation_key", "id", "member_ids", "summary"}),
    "Concept": frozenset({"id", "kind", "name"}),
    "Configuration": frozenset(
        {
            "configuration_kind",
            "id",
            "positions",
            "provenance",
            "public_export_allowed",
            "recorded_at",
            "rights_class",
            "statement",
            "temporal",
            "visibility",
        }
    ),
    "CorpusRevision": frozenset({"content_digest", "id", "recorded_at"}),
    "Correspondence": frozenset({"id", "members", "temporal_answer"}),
    "CreativeMapping": frozenset({"id", "source_id", "target_id"}),
    "DerivedArtifact": frozenset(
        {
            "artifact_content_hash",
            "derivation_key",
            "id",
            "parent_digests",
            "transform_kind",
            "transform_version",
        }
    ),
    "Diagram": frozenset({"id", "manifestation_id", "name"}),
    "DigitalManifestation": frozenset(
        {
            "availability",
            "edition_id",
            "format",
            "id",
            "public_export_allowed",
            "rights_class",
            "rights_evidence",
            "rights_statement",
            "sha256",
            "storage_uri",
        }
    ),
    "DistillationRun": frozenset({"derivation_key", "id", "recorded_at"}),
    "Domain": frozenset({"id", "kind", "name"}),
    "Edition": frozenset({"id", "name", "work_id"}),
    "EmbeddingRecord": frozenset({"derivation_key", "dimension", "id", "model_fingerprint", "subject_id"}),
    "EpistemicAxes": frozenset(
        {
            "creative_potential",
            "historical_evidence",
            "lens_relevance",
            "noetic_authority",
            "perennial_resonance",
            "symbolic_resonance",
        }
    ),
    "Figure": frozenset({"id", "manifestation_id", "name"}),
    "GraphSnapshot": frozenset({"derivation_key", "document_digest", "id"}),
    "HierarchicalSummary": frozenset({"derivation_key", "id", "summary"}),
    "HolographicPath": frozenset({"id", "node_ids"}),
    "HumanAnchor": frozenset(),
    "Interpretation": frozenset({"assertion_id", "id", "interpretation_boundary"}),
    "LearningPath": frozenset({"id", "step_ids"}),
    "Lens": frozenset({"id", "kind", "name"}),
    "LensExecutionPlan": frozenset({"id", "input_ids", "lens_ids", "mode"}),
    "NodeFacetBundle": frozenset({"facet_ids", "id", "node_id"}),
    "Operator": frozenset({"id", "kind", "name"}),
    "Participant": frozenset({"entity_id", "role"}),
    "Passage": frozenset(
        {
            "content_digest",
            "end_byte",
            "extraction_revision",
            "id",
            "language",
            "manifestation_id",
            "start_byte",
        }
    ),
    "Predicate": frozenset({"normalized_operator", "relation_family"}),
    "Primitive": frozenset({"id", "kind", "name"}),
    "ProjectionEvent": frozenset({"derivation_key", "id", "projection_kind", "recorded_at", "source_id"}),
    "Provenance": frozenset(),
    "Ratio": frozenset({"denominator", "id", "kind", "name", "numerator"}),
    "ReviewDecision": frozenset(
        {"candidate_id", "decision", "id", "rationale", "recorded_at", "reviewer_id", "temporal"}
    ),
    "SemanticEntity": frozenset({"id", "kind", "name"}),
    "Source": frozenset({"edition_id", "id", "work_id"}),
    "SpecificationRecord": frozenset({"id", "specification"}),
    "State": frozenset({"id", "kind", "name"}),
    "Symbol": frozenset({"id", "kind", "name"}),
    "Temporal": frozenset({"temporal_answer"}),
    "TemporalDocument": frozenset({"temporal_answer"}),
    "TopicCandidate": frozenset({"derivation_key", "id", "label", "member_ids"}),
    "Topology": frozenset({"id", "kind", "name", "topology_kind"}),
    "Tradition": frozenset({"id", "name"}),
    "Transformation": frozenset({"derivation_key", "id", "inputs", "transform_kind", "transform_version"}),
    "Translation": frozenset({"id", "language", "passage_id"}),
    "TranslationSegment": frozenset({"id", "revision", "status", "text", "translation_id"}),
    "Work": frozenset({"id", "name"}),
}

# (record class name, field name) -> the ``min_length`` the field's own string or tuple carries.
# Covers every string or tuple field typed with ``Field(min_length=...)`` in ``holomind.domain``;
# completeness in both directions is enforced by test_reflected_min_length_fields_match_the_expected_manifest.
EXPECTED_MIN_LENGTH_FIELDS: dict[tuple[str, str], int] = {
    ("Assertion", "interpretation_boundary"): 1,
    ("Assertion", "participants"): 1,
    ("Assertion", "statement"): 1,
    ("AssertionDocument", "interpretation_boundary"): 1,
    ("AssertionDocument", "statement"): 1,
    ("Citation", "edition"): 1,
    ("Citation", "language"): 1,
    ("Citation", "quoted_text"): 1,
    ("Citation", "rights_statement"): 1,
    ("Citation", "work"): 1,
    ("Configuration", "interpretation_boundary"): 1,
    ("Configuration", "positions"): 1,
    ("Configuration", "statement"): 1,
    ("Correspondence", "members"): 2,
    ("Passage", "language"): 1,
    ("Translation", "language"): 1,
}


def _min_length_fields(cls: type[CanonicalRecord]) -> dict[str, int]:
    """Every field of ``cls`` carrying a ``min_length`` constraint, mapped to that bound.

    Read from ``FieldInfo.metadata`` directly, the same place ``Field(min_length=...)`` deposits the
    constraint object, rather than from the annotation: unlike a pattern or a Literal member set, a
    length bound is not part of the type itself and so cannot be found by inspecting type hints.
    """
    fields = {}
    for field_name, field_info in cls.model_fields.items():
        length_constraint = next(
            (metadatum for metadatum in field_info.metadata if hasattr(metadatum, "min_length")), None
        )
        if length_constraint is not None and length_constraint.min_length is not None:
            fields[field_name] = length_constraint.min_length
    return fields


def _record_class(name: str) -> type[CanonicalRecord]:
    return next(candidate for candidate in DOMAIN_RECORDS if candidate.__name__ == name)


def test_every_domain_record_class_has_a_minimal_instance():
    names = {cls.__name__ for cls in DOMAIN_RECORDS}
    assert names == set(INSTANCES)


def test_every_record_is_frozen_and_strict_and_refuses_attribute_assignment():
    for cls in DOMAIN_RECORDS:
        assert cls.model_config.get("frozen") is True, cls.__name__
        assert cls.model_config.get("strict") is True, cls.__name__
        instance = INSTANCES[cls.__name__]
        field_name = next(iter(cls.model_fields))
        with pytest.raises(ValidationError):
            setattr(instance, field_name, getattr(instance, field_name))


def test_strict_mode_refuses_lax_scalar_coercion():
    base = json.loads(INSTANCES["DigitalManifestation"].model_dump_json())
    base["public_export_allowed"] = "yes"
    with pytest.raises(ValidationError):
        DigitalManifestation.model_validate_json(json.dumps(base))

    base = json.loads(INSTANCES["Passage"].model_dump_json())
    base["start_byte"] = "5"
    with pytest.raises(ValidationError):
        Passage.model_validate_json(json.dumps(base))

    base = json.loads(INSTANCES["Participant"].model_dump_json())
    base["position"] = 0.0
    with pytest.raises(ValidationError):
        Participant.model_validate_json(json.dumps(base))

    base = json.loads(INSTANCES["Participant"].model_dump_json())
    base["position"] = True
    with pytest.raises(ValidationError):
        Participant.model_validate_json(json.dumps(base))


def test_shared_vocabulary_named_fields_are_literal_typed_and_match_shared_vocabularies():
    # Field-name matching, not just "whichever fields happen to already be Literal": a
    # shared-vocabulary-named field that has lost its Literal typing must fail this test rather
    # than silently drop out of it.
    checked = []
    for cls in DOMAIN_RECORDS:
        hints = typing.get_type_hints(cls, include_extras=False)
        for field_name in cls.model_fields:
            if field_name not in SHARED_VOCABULARIES:
                continue
            members = _literal_args(hints.get(field_name))
            assert members is not None, f"{cls.__name__}.{field_name} is not Literal-typed"
            assert tuple(members) == tuple(SHARED_VOCABULARIES[field_name]), (cls.__name__, field_name)
            checked.append((cls.__name__, field_name))
    assert checked, "expected at least one shared-vocabulary-named literal field"


def test_epistemic_axes_fields_are_all_typed_with_the_epistemic_axis_value_vocabulary():
    # EpistemicAxes' six fields are not named after the shared vocabulary they draw from, so the
    # generic name-matching assertion above cannot see them; pin them here directly instead.
    literal_fields = _literal_fields(EpistemicAxes)
    assert set(literal_fields) == set(EpistemicAxes.model_fields)
    for field_name, members in literal_fields.items():
        assert tuple(members) == tuple(SHARED_VOCABULARIES["epistemic_axis_value"]), field_name


def test_semantic_entity_kind_is_literal_typed_with_the_graph_node_kind_vocabulary():
    # "kind" does not itself match the shared vocabulary name "graph_node_kind", so pin it here.
    for cls in (SemanticEntity, Concept, Domain, Lens, Operator, Primitive, Ratio, State, Symbol, Topology):
        literal_fields = _literal_fields(cls)
        assert "kind" in literal_fields, cls.__name__
        assert tuple(literal_fields["kind"]) == tuple(SHARED_VOCABULARIES["graph_node_kind"]), cls.__name__


def test_configuration_kind_and_projection_kind_are_literal_typed_with_their_internal_vocabularies():
    configuration_literal_fields = _literal_fields(Configuration)
    assert "configuration_kind" in configuration_literal_fields
    assert tuple(configuration_literal_fields["configuration_kind"]) == tuple(CONFIGURATION_KIND)
    projection_literal_fields = _literal_fields(ProjectionEvent)
    assert "projection_kind" in projection_literal_fields
    assert tuple(projection_literal_fields["projection_kind"]) == tuple(PROJECTION_KIND)


def test_internal_lifecycle_and_selection_vocabularies_carry_no_third_answer():
    third_answers = {"UNKNOWN", "UNDETERMINED", "NOT_APPLICABLE"}
    no_third_answer = {
        "VISIBILITY": VISIBILITY,
        "TRANSFORM_KIND": TRANSFORM_KIND,
        "TRANSLATION_SEGMENT_STATUS": TRANSLATION_SEGMENT_STATUS,
        "ENTITY_LAYER": ENTITY_LAYER,
        "CONFIGURATION_KIND": CONFIGURATION_KIND,
        "PROJECTION_KIND": PROJECTION_KIND,
    }
    for name, members in no_third_answer.items():
        assert not third_answers.intersection(members), name
    has_third_answer = {
        "PARTICIPANT_ROLE": PARTICIPANT_ROLE,
        "CANDIDATE_DISPOSITION": CANDIDATE_DISPOSITION,
        "MANIFESTATION_FORMAT": MANIFESTATION_FORMAT,
    }
    for name, members in has_third_answer.items():
        assert third_answers.intersection(members), name
    all_internal_vocabularies = {
        attribute_name: getattr(internal_vocabularies_module, attribute_name)
        for attribute_name in dir(internal_vocabularies_module)
        if attribute_name.isupper()
        and isinstance(getattr(internal_vocabularies_module, attribute_name), tuple)
    }
    exactly_third_answer = {
        name
        for name, members in all_internal_vocabularies.items()
        if all(isinstance(member, str) for member in members) and third_answers.intersection(members)
    }
    assert exactly_third_answer == set(has_third_answer)


# --- Explicit literal-field manifest -------------------------------------------------------


def test_expected_literal_fields_have_exact_vocabulary_members():
    """Every manifest pair's annotation is exactly a Literal matching the named vocabulary tuple."""
    for (cls_name, field_name), constant_name in EXPECTED_LITERAL_FIELDS.items():
        members = _literal_fields(_record_class(cls_name)).get(field_name)
        assert members is not None, f"{cls_name}.{field_name} is not Literal-typed"
        assert tuple(members) == tuple(VOCABULARY_CONSTANTS[constant_name]), (cls_name, field_name)


def test_reflected_literal_fields_match_the_expected_literal_manifest():
    """Completeness in both directions: a new or removed Literal field fails this test."""
    reflected = {(cls.__name__, field_name) for cls in DOMAIN_RECORDS for field_name in _literal_fields(cls)}
    assert reflected == set(EXPECTED_LITERAL_FIELDS)


def test_expected_literal_fields_refuse_out_of_vocabulary_case_and_padded_members():
    """Every manifested vocabulary field refuses a non-member, a case-flipped member, and a padded
    member; no all-lowercase or all-uppercase vocabulary is skipped."""
    exercised: list[tuple[str, str]] = []
    for (cls_name, field_name), constant_name in EXPECTED_LITERAL_FIELDS.items():
        members = VOCABULARY_CONSTANTS[constant_name]
        if not all(isinstance(member, str) for member in members):
            continue
        reference = members[0]
        candidates = ["NOT_A_MEMBER"]
        if reference.lower() != reference and reference.lower() not in members:
            candidates.append(reference.lower())
        if reference.upper() != reference and reference.upper() not in members:
            candidates.append(reference.upper())
        candidates.append(f" {reference} ")
        cls = _record_class(cls_name)
        base = json.loads(INSTANCES[cls_name].model_dump_json())
        for value in candidates:
            mutated = dict(base)
            mutated[field_name] = value
            with pytest.raises(ValidationError):
                cls.model_validate_json(json.dumps(mutated))
        exercised.append((cls_name, field_name))
    expected_exercised = [
        key
        for key, constant_name in EXPECTED_LITERAL_FIELDS.items()
        if all(isinstance(member, str) for member in VOCABULARY_CONSTANTS[constant_name])
    ]
    assert exercised == expected_exercised


# --- Explicit pattern-field manifest -----------------------------------------------------------


def test_expected_pattern_fields_have_exact_pattern():
    """Every manifest pair's field carries exactly the named alias's pattern."""
    for (cls_name, field_name), alias in EXPECTED_PATTERN_FIELDS.items():
        hints = typing.get_type_hints(_record_class(cls_name), include_extras=True)
        pattern = _pattern_of(hints.get(field_name))
        assert pattern == ALIAS_PATTERNS[alias], (cls_name, field_name)


def test_reflected_pattern_fields_match_the_expected_pattern_manifest():
    """Completeness in both directions: a new or removed pattern-typed field fails this test."""
    reflected = {(cls.__name__, field_name) for cls in DOMAIN_RECORDS for field_name in _pattern_fields(cls)}
    assert reflected == set(EXPECTED_PATTERN_FIELDS)


def _pattern_negative_value(alias: str, current: object) -> object:
    """A value that refuses the named alias's pattern. A list-shaped ``current`` (a
    ``tuple[X, ...]`` field on the wire) is mutated at one member only, so the refusal comes from
    that member's pattern, not from a value of the wrong shape replacing the whole list."""
    if isinstance(current, list):
        member = current[0] if current else None
        return [_pattern_negative_value(alias, member), *current[1:]]
    if alias == "Sha256":
        return "F" * 64
    if alias == "Rfc3339":
        return "yesterday"
    if alias == "IsoDateOrDatetime":
        return "not-a-date"
    if alias == "SafeUrlOrId":
        return chr(47) + "absolute-value"
    if alias == "CanonicalId":
        base = current if isinstance(current, str) and current else "hm.synthetic"
        return base + chr(0xFEFF)
    if alias == "Semver":
        return "not-a-semver"
    raise AssertionError(f"no negative value defined for alias {alias!r}")


def test_expected_pattern_fields_refuse_their_negative_value():
    exercised: list[tuple[str, str]] = []
    for (cls_name, field_name), alias in EXPECTED_PATTERN_FIELDS.items():
        cls = _record_class(cls_name)
        base = json.loads(INSTANCES[cls_name].model_dump_json())
        mutated = dict(base)
        mutated[field_name] = _pattern_negative_value(alias, base.get(field_name))
        with pytest.raises(ValidationError):
            cls.model_validate_json(json.dumps(mutated))
        exercised.append((cls_name, field_name))
    assert exercised == list(EXPECTED_PATTERN_FIELDS)


# --- Explicit integer-field manifest -------------------------------------------------------


def test_reflected_integer_fields_match_the_expected_integer_manifest():
    """Completeness in both directions: a new or removed ``int``-typed field fails this test."""
    reflected = {(cls.__name__, field_name) for cls in DOMAIN_RECORDS for field_name in _integer_fields(cls)}
    assert reflected == set(EXPECTED_INTEGER_FIELDS)


def test_expected_integer_fields_admit_the_safe_integer_maximum_and_refuse_one_past_it():
    """Every manifested integer field, tested at its own ``ge``/``le`` constraints in isolation from
    any cross-field validator (``start_byte`` and ``end_byte`` cannot both sit at the maximum in the
    same record, since one must exceed the other): ``2**53 - 1`` is admitted, ``2**53`` is refused."""
    exercised: list[tuple[str, str]] = []
    for cls_name, field_name in EXPECTED_INTEGER_FIELDS:
        field_info = _integer_fields(_record_class(cls_name))[field_name]
        adapter = TypeAdapter(field_info.rebuild_annotation())
        assert adapter.validate_python(SAFE_INTEGER_MAX, strict=True) == SAFE_INTEGER_MAX
        with pytest.raises(ValidationError):
            adapter.validate_python(SAFE_INTEGER_MAX + 1, strict=True)
        exercised.append((cls_name, field_name))
    assert set(exercised) == set(EXPECTED_INTEGER_FIELDS)


# --- Explicit requiredness and min-length manifests --------------------------------------------


def test_reflected_required_fields_match_the_expected_required_manifest():
    """Completeness in both directions: a field silently made optional, or a new required field the
    manifest never learned about, fails this test."""
    reflected = {
        cls.__name__: frozenset(name for name, info in cls.model_fields.items() if info.is_required())
        for cls in DOMAIN_RECORDS
    }
    assert reflected == EXPECTED_REQUIRED_FIELDS


def test_expected_required_fields_are_refused_when_absent():
    """Every manifested required field: the valid instance with that field's key removed is refused
    (JSON mode, so a tuple field's removed key is a genuinely absent key, not a coerced empty list)."""
    exercised: list[tuple[str, str]] = []
    for cls_name, field_names in EXPECTED_REQUIRED_FIELDS.items():
        cls = _record_class(cls_name)
        base = json.loads(INSTANCES[cls_name].model_dump_json())
        for field_name in field_names:
            mutated = dict(base)
            del mutated[field_name]
            with pytest.raises(ValidationError):
                cls.model_validate_json(json.dumps(mutated))
            exercised.append((cls_name, field_name))
    expected_exercised = {
        (cls_name, field_name)
        for cls_name, field_names in EXPECTED_REQUIRED_FIELDS.items()
        for field_name in field_names
    }
    assert set(exercised) == expected_exercised
    assert exercised, "expected at least one required field to exercise"


def test_reflected_min_length_fields_match_the_expected_manifest():
    """Completeness in both directions: a field silently unconstrained, or a new min-length field the
    manifest never learned about, fails this test."""
    reflected = {
        (cls.__name__, field_name): min_length
        for cls in DOMAIN_RECORDS
        for field_name, min_length in _min_length_fields(cls).items()
    }
    assert reflected == EXPECTED_MIN_LENGTH_FIELDS


def test_expected_min_length_fields_refuse_the_empty_value():
    """Every manifested min-length field refuses an empty value of its own shape (an empty string for
    a string field, an empty list for a tuple field)."""
    exercised: list[tuple[str, str]] = []
    for cls_name, field_name in EXPECTED_MIN_LENGTH_FIELDS:
        cls = _record_class(cls_name)
        base = json.loads(INSTANCES[cls_name].model_dump_json())
        mutated = dict(base)
        mutated[field_name] = [] if isinstance(mutated[field_name], list) else ""
        with pytest.raises(ValidationError):
            cls.model_validate_json(json.dumps(mutated))
        exercised.append((cls_name, field_name))
    assert exercised == list(EXPECTED_MIN_LENGTH_FIELDS)


# --- One negative per validator -------------------------------------------------------------


@pytest.mark.parametrize("start_byte,end_byte", [(10, 10), (10, 5)])
def test_citation_refuses_equal_or_reversed_byte_range(start_byte: int, end_byte: int):
    base = json.loads(INSTANCES["Citation"].model_dump_json())
    base["start_byte"] = start_byte
    base["end_byte"] = end_byte
    with pytest.raises(ValidationError):
        Citation.model_validate_json(json.dumps(base))


@pytest.mark.parametrize("field_name", ["work", "edition"])
def test_citation_refuses_a_missing_bibliographic_field(field_name: str):
    base = json.loads(INSTANCES["Citation"].model_dump_json())
    del base[field_name]
    with pytest.raises(ValidationError):
        Citation.model_validate_json(json.dumps(base))


@pytest.mark.parametrize("field_name", ["work", "edition"])
def test_citation_refuses_an_empty_bibliographic_field(field_name: str):
    base = json.loads(INSTANCES["Citation"].model_dump_json())
    base[field_name] = ""
    with pytest.raises(ValidationError):
        Citation.model_validate_json(json.dumps(base))


def test_citation_refuses_a_valid_to_before_valid_from_of_the_same_shape():
    base = json.loads(INSTANCES["Citation"].model_dump_json())
    base["valid_from"] = "2026-06-01T00:00:00Z"
    base["valid_to"] = "2026-01-01T00:00:00Z"
    with pytest.raises(ValidationError):
        Citation.model_validate_json(json.dumps(base))


@pytest.mark.parametrize(
    ("cls_name", "field_name"),
    [("Citation", "language"), ("Passage", "language"), ("Translation", "language")],
)
def test_language_field_refuses_an_empty_string(cls_name: str, field_name: str):
    cls = _record_class(cls_name)
    base = json.loads(INSTANCES[cls_name].model_dump_json())
    base[field_name] = ""
    with pytest.raises(ValidationError):
        cls.model_validate_json(json.dumps(base))


@pytest.mark.parametrize("start_byte,end_byte", [(10, 10), (10, 5)])
def test_passage_refuses_equal_or_reversed_byte_range(start_byte: int, end_byte: int):
    base = json.loads(INSTANCES["Passage"].model_dump_json())
    base["start_byte"] = start_byte
    base["end_byte"] = end_byte
    with pytest.raises(ValidationError):
        Passage.model_validate_json(json.dumps(base))


@pytest.mark.parametrize(
    "storage_uri",
    [
        chr(47) + "absolute" + chr(47) + "manifestation.txt",
        chr(126) + chr(47) + "home" + chr(47) + "manifestation.txt",
        "C:" + chr(92) + "drive" + chr(92) + "manifestation.txt",
        "FILE:" + chr(47) + chr(47) + "manifestation.txt",
    ],
)
def test_storage_uri_refuses_absolute_home_drive_and_file_scheme(storage_uri: str):
    base = json.loads(INSTANCES["DigitalManifestation"].model_dump_json())
    base["storage_uri"] = storage_uri
    with pytest.raises(ValidationError):
        DigitalManifestation.model_validate_json(json.dumps(base))


@pytest.mark.parametrize("sha256", ["0" * 63, "F" * 64])
def test_sha256_field_refuses_a_short_or_uppercase_digest(sha256: str):
    base = json.loads(INSTANCES["DigitalManifestation"].model_dump_json())
    base["sha256"] = sha256
    with pytest.raises(ValidationError):
        DigitalManifestation.model_validate_json(json.dumps(base))


def test_topology_refuses_symbolic_compression_that_is_not_marked_deferred():
    base = json.loads(INSTANCES["Topology"].model_dump_json())
    base["topology_kind"] = "SymbolicCompression"
    base["deferred"] = False
    with pytest.raises(ValidationError):
        Topology.model_validate_json(json.dumps(base))


@pytest.mark.parametrize("positions", [(0, 0, 1), (1, 0, 2)])
def test_configuration_refuses_duplicate_positions(positions: tuple[int, int, int]):
    # [0, 0, 2] (today's control) is refused only because "1" ends up missing, which a validator that
    # merely checked completeness (a set equal to range(n)) would already catch for the wrong reason.
    # [1, 0, 2] has no repeated value at all, so it only fails a validator that also checks each
    # position matches its own array index; [0, 0, 1] repeats a value while a "2" also goes missing.
    base = json.loads(INSTANCES["Configuration"].model_dump_json())
    for entry, position in zip(base["positions"], positions, strict=True):
        entry["position"] = position
    with pytest.raises(ValidationError):
        Configuration.model_validate_json(json.dumps(base))


def test_configuration_refuses_gapped_positions():
    base = json.loads(INSTANCES["Configuration"].model_dump_json())
    base["positions"][-1]["position"] = len(base["positions"]) + 1
    with pytest.raises(ValidationError):
        Configuration.model_validate_json(json.dumps(base))


def test_assertion_refuses_self_supersession():
    base = json.loads(INSTANCES["Assertion"].model_dump_json())
    base["supersedes"] = base["id"]
    with pytest.raises(ValidationError):
        Assertion.model_validate_json(json.dumps(base))


def test_assertion_refuses_duplicate_evidence_ids():
    citation = json.loads(INSTANCES["Citation"].model_dump_json())
    base = json.loads(INSTANCES["Assertion"].model_dump_json())
    base["evidence"] = [citation, citation]
    with pytest.raises(ValidationError):
        Assertion.model_validate_json(json.dumps(base))


def test_recorded_at_refuses_a_non_rfc3339_value():
    base = json.loads(INSTANCES["Assertion"].model_dump_json())
    base["recorded_at"] = "2026-01-01"
    with pytest.raises(ValidationError):
        Assertion.model_validate_json(json.dumps(base))


def test_identifier_refuses_a_zero_width_no_break_space():
    base = json.loads(INSTANCES["Assertion"].model_dump_json())
    base["id"] = base["id"] + chr(0xFEFF)
    with pytest.raises(ValidationError):
        Assertion.model_validate_json(json.dumps(base))


def test_citation_refuses_an_empty_quoted_text():
    base = json.loads(INSTANCES["Citation"].model_dump_json())
    base["quoted_text"] = ""
    with pytest.raises(ValidationError):
        Citation.model_validate_json(json.dumps(base))


def test_assertion_document_refuses_duplicate_evidence_ids():
    base = json.loads(INSTANCES["AssertionDocument"].model_dump_json())
    base["evidence"] = ["hm.citation.duplicate-01", "hm.citation.duplicate-01"]
    with pytest.raises(ValidationError):
        AssertionDocument.model_validate_json(json.dumps(base))


def test_assertion_document_refuses_self_supersession():
    base = json.loads(INSTANCES["AssertionDocument"].model_dump_json())
    base["supersedes"] = base["id"]
    with pytest.raises(ValidationError):
        AssertionDocument.model_validate_json(json.dumps(base))


def test_assertion_document_nested_temporal_refuses_a_valid_to_before_valid_from():
    base = json.loads(INSTANCES["AssertionDocument"].model_dump_json())
    base["temporal"]["valid_from"] = "2026-06-01T00:00:00Z"
    base["temporal"]["valid_to"] = "2026-01-01T00:00:00Z"
    with pytest.raises(ValidationError):
        AssertionDocument.model_validate_json(json.dumps(base))
