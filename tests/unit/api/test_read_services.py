import ast
import importlib.util
import inspect
import logging
from pathlib import Path

import pydantic
import pytest

from holomind.api.services import read_services as read_services_module
from holomind.api.services.read_services import (
    AssertionDTO,
    AssertionReader,
    AssertionReadService,
    AudienceRefused,
    CitationDTO,
    CitationReadService,
    ManifestationReader,
    TextGateDTO,
)
from holomind.domain.documentary import Citation, DigitalManifestation, HumanAnchor
from holomind.domain.epistemic import (
    Assertion,
    EpistemicAxes,
    Participant,
    Predicate,
    Provenance,
    Temporal,
)
from holomind.persistence.repositories import (
    AssertionRepository,
    ManifestationRepository,
    _AppendOnlyRepository,
)


class FakeReader:
    def __init__(self, records, successors=None):
        self._records = {record.id: record for record in records}
        self._calls = []
        self._successors = {} if successors is None else successors

    def get(self, id):
        self._calls.append(("get", id))
        return self._records.get(id)

    def successor(self, id):
        self._calls.append(("successor", id))
        return self._successors.get(id)


def _citation(identifier, *, manifestation="manifestation.synthetic", rights="ORIGINAL", export=True,
              language="en", work="Synthetic", edition="Synthetic", temporal_answer="undetermined",
              quoted="Synthetic passage.") -> Citation:
    return Citation(
        id=identifier, manifestation_id=manifestation, content_digest="0" * 64,
        start_byte=0, end_byte=1, quoted_text=quoted, language=language,
        temporal_answer=temporal_answer, recorded_at="1970-01-01T00:00:00Z",
        work=work, edition=edition, rights_class=rights,
        public_export_allowed=export,
    )


def _manifestation(identifier="manifestation.synthetic", *, rights="ORIGINAL", export=True, sha256="1" * 64, licence="project_owned", statement="Synthetic manifestation.") -> DigitalManifestation:
    return DigitalManifestation(
        id=identifier, edition_id="edition.synthetic", sha256=sha256,
        storage_uri="manifestation.storage.synthetic",
        availability="AVAILABLE", rights_statement=statement,
        rights_evidence="rights.example.a",
        public_export_allowed=export, rights_class=rights, licence_id=licence, format="text",
    )


def _assertion(identifier, *, visibility="private", status="approved", evidence=None, rights="ORIGINAL", export=False, provenance=None, temporal=None, recorded_at="1970-01-01T00:00:00Z") -> Assertion:
    return Assertion(
        id=identifier, statement=f"Synthetic read witness for {identifier}.",
        predicate=Predicate(relation_family="cites", normalized_operator="describes"),
        participants=(Participant(entity_id="entity.t.seed", role="subject"),),
        claim_type="interpretive", reading_layer="symbolic_allegorical",
        grounding_mode="mystical_perennial",
        axes=EpistemicAxes(
            historical_evidence="LOW", noetic_authority="HIGH",
            perennial_resonance="HIGH", symbolic_resonance="MEDIUM",
            lens_relevance="LOW", creative_potential="MEDIUM",
        ),
        noetic_facet="perennial_traditional",
        evidence=tuple(evidence) if evidence is not None else (_citation(f"citation.{identifier}"),),
        provenance=Provenance() if provenance is None else provenance,
        temporal=Temporal(temporal_answer="undetermined") if temporal is None else temporal,
        recorded_at=recorded_at, status=status,
        interpretation_boundary=f"Limited to the synthetic witness {identifier}.",
        visibility=visibility, rights_class=rights, public_export_allowed=export,
    )


def test_internal_audience_reads_a_private_assertion_with_citation_ids_only():
    assertion = _assertion("a")
    result = AssertionReadService(FakeReader([assertion])).get_assertion("a", "internal")
    assert result is not None
    assert result.evidence == ("citation.a",)
    assert not hasattr(result, "quoted_text")
    for field in AssertionDTO.model_fields:
        if field != "evidence":
            assert getattr(result, field) == getattr(assertion, field)


def test_public_audience_is_refused_before_any_read():
    assertions = FakeReader([_assertion("a")])
    manifestations = FakeReader([_manifestation()])
    assertion_service = AssertionReadService(assertions)
    citation_service = CitationReadService(assertions, manifestations)
    for audience in ("public", "", "INTERNAL", None, " internal", "internal ", "Internal", "internal\n", "internal\x00"):
        with pytest.raises(AudienceRefused):
            assertion_service.get_assertion("a", audience)
        with pytest.raises(AudienceRefused):
            citation_service.get_assertion_citations("a", audience)
    assert assertions._calls == []
    assert manifestations._calls == []


def test_quarantine_assertion_is_indistinguishable_from_absent():
    assertions = FakeReader([_assertion("a", visibility="quarantine")])
    manifestations = FakeReader([_manifestation()])
    assertion_service = AssertionReadService(assertions)
    citation_service = CitationReadService(assertions, manifestations)
    for identifier in ("a", "missing"):
        assert assertion_service.get_assertion(identifier, "internal") is None
        assert citation_service.get_assertion_citations(identifier, "internal") is None
    assert manifestations._calls == []


@pytest.mark.parametrize("status", ("candidate", "review_required", "deprecated", "superseded"))
def test_non_approved_assertion_is_indistinguishable_from_absent(status):
    assertions = FakeReader([_assertion("a", status=status)])
    manifestations = FakeReader([_manifestation()])
    assertion_service = AssertionReadService(assertions)
    citation_service = CitationReadService(assertions, manifestations)
    for identifier in ("a", "missing"):
        assert assertion_service.get_assertion(identifier, "internal") is None
        assert citation_service.get_assertion_citations(identifier, "internal") is None
    assert manifestations._calls == []


def test_retired_assertion_is_indistinguishable_from_absent():
    assertions = FakeReader([_assertion("a")], successors={"a": "a.rev2"})
    manifestations = FakeReader([_manifestation()])
    assertion_service = AssertionReadService(assertions)
    citation_service = CitationReadService(assertions, manifestations)
    for identifier in ("a", "missing"):
        assert assertion_service.get_assertion(identifier, "internal") is None
        assert citation_service.get_assertion_citations(identifier, "internal") is None
    assert manifestations._calls == []


def test_citation_gate_open_only_with_live_rights_and_both_export_flags():
    assertion = _assertion("a")
    service = CitationReadService(FakeReader([assertion]), FakeReader([_manifestation()]))
    result = service.get_assertion_citations("a", "internal")
    assert isinstance(result, tuple)
    assert len(result) == 1
    assert result[0].text_gate.status == "OPEN"
    assert result[0].text_gate.reason is None
    assert result[0].quoted_text == "Synthetic passage."


@pytest.mark.parametrize(
    ("manifestation", "citation"),
    [
        (None, _citation("citation.a")),
        (_manifestation(export=False), _citation("citation.a")),
        (_manifestation(), _citation("citation.a", export=False)),
        (
            _manifestation(rights="PRIVATE_RESEARCH_ONLY"),
            _citation("citation.a", rights="PRIVATE_RESEARCH_ONLY"),
        ),
        (_manifestation(rights="PUBLIC_DOMAIN"), _citation("citation.a")),
    ],
)
def test_citation_gate_withheld_negative_controls(manifestation, citation):
    assertion = _assertion("a", evidence=[citation])
    manifestations = FakeReader([] if manifestation is None else [manifestation])
    result = CitationReadService(FakeReader([assertion]), manifestations).get_assertion_citations(
        "a", "internal"
    )
    assert result is not None
    assert len(result) == 1
    assert result[0].text_gate.status == "WITHHELD"
    assert result[0].text_gate.reason is None
    assert result[0].quoted_text is None
    assert citation.quoted_text not in repr(result)


@pytest.mark.parametrize(
    ("cited", "head", "successors", "expected"),
    [
        (
            _manifestation(export=False),
            _manifestation("manifestation.head"),
            {"manifestation.synthetic": "manifestation.head"},
            "OPEN",
        ),
        (
            _manifestation(),
            _manifestation("manifestation.head", export=False),
            {"manifestation.synthetic": "manifestation.head"},
            "WITHHELD",
        ),
        (
            _manifestation(),
            _manifestation("manifestation.head", sha256="2" * 64),
            {"manifestation.synthetic": "manifestation.head"},
            "WITHHELD",
        ),
        (
            _manifestation(),
            None,
            {"manifestation.synthetic": "manifestation.head"},
            "WITHHELD",
        ),
        (
            _manifestation(),
            _manifestation("manifestation.head"),
            {"manifestation.synthetic": "manifestation.head", "manifestation.head": "manifestation.synthetic"},
            "WITHHELD",
        ),
    ],
)
def test_citation_gate_reads_the_live_manifestation_head(cited, head, successors, expected):
    records = [cited] if head is None else [cited, head]
    service = CitationReadService(FakeReader([_assertion("a")]), FakeReader(records, successors))
    result = service.get_assertion_citations("a", "internal")
    assert result is not None
    assert result[0].text_gate.status == expected
    assert result[0].text_gate.reason is None
    assert result[0].quoted_text == ("Synthetic passage." if expected == "OPEN" else None)


def test_citation_gate_stops_at_a_cycle():
    citation = _citation("citation.a", manifestation="a")
    manifestations = FakeReader(
        [_manifestation("a"), _manifestation("b")], {"a": "b", "b": "a"}
    )
    service = CitationReadService(FakeReader([_assertion("a", evidence=[citation])]), manifestations)
    result = service.get_assertion_citations("a", "internal")
    assert result is not None
    assert result[0].text_gate.status == "WITHHELD"
    assert result[0].quoted_text is None
    assert len([call for call in manifestations._calls if call[0] == "successor"]) <= 2


@pytest.mark.parametrize(
    ("licence", "statement", "expected"),
    [
        (None, "Synthetic manifestation.", "WITHHELD"),
        ("other", "Synthetic manifestation.", "WITHHELD"),
        ("cc_by", "", "WITHHELD"),
        ("cc_by_sa", "", "WITHHELD"),
        ("cc_by", "Synthetic attribution.", "OPEN"),
    ],
)
def test_citation_gate_requires_a_public_licence_and_attribution(licence, statement, expected):
    manifestation = _manifestation(licence=licence, statement=statement)
    service = CitationReadService(FakeReader([_assertion("a")]), FakeReader([manifestation]))
    result = service.get_assertion_citations("a", "internal")
    assert result is not None
    assert result[0].text_gate.status == expected
    assert result[0].quoted_text == ("Synthetic passage." if expected == "OPEN" else None)


@pytest.mark.parametrize(
    ("head", "citation", "expected"),
    [
        (
            _manifestation("manifestation.head", rights="PRIVATE_RESEARCH_ONLY"),
            _citation("citation.a"),
            "WITHHELD",
        ),
        (_manifestation("manifestation.head"), _citation("citation.a"), "OPEN"),
        (_manifestation("manifestation.head", licence="other"), _citation("citation.a"), "WITHHELD"),
        (
            _manifestation("manifestation.head", licence="cc_by", statement=""),
            _citation("citation.a"),
            "WITHHELD",
        ),
    ],
)
def test_citation_gate_reads_rights_from_the_head_not_the_cited_record(head, citation, expected):
    cited = _manifestation()
    assertions = FakeReader([_assertion("a", evidence=[citation])])
    manifestations = FakeReader(
        [cited, head], {"manifestation.synthetic": "manifestation.head"}
    )
    result = CitationReadService(assertions, manifestations).get_assertion_citations("a", "internal")
    assert result is not None
    assert result[0].text_gate.status == expected
    assert result[0].quoted_text == ("Synthetic passage." if expected == "OPEN" else None)


def test_unending_successor_chain_is_withheld():
    class UnendingReader:
        def __init__(self):
            self._calls = 0

        def get(self, id):
            return _manifestation()

        def successor(self, id):
            self._calls += 1
            if self._calls == 1001:
                raise AssertionError("walk not bounded")
            return id + "x"

    reader = UnendingReader()
    service = CitationReadService(FakeReader([_assertion("a")]), reader)
    result = service.get_assertion_citations("a", "internal")
    assert result is not None
    assert result[0].text_gate.status == "WITHHELD"
    assert result[0].quoted_text is None
    assert reader._calls == 1000


@pytest.mark.parametrize(("hops", "expected"), [(2, "OPEN"), (999, "OPEN"), (1000, "WITHHELD")])
def test_chain_walk_bound_matches_the_projector(hops, expected):
    class ChainReader:
        def get(self, id):
            return _manifestation()

        def successor(self, id):
            next_index = int(id[1:]) + 1
            return f"m{next_index}" if next_index <= hops else None

    assert read_services_module._CHAIN_WALK_BOUND == 1000
    citation = _citation("citation.a", manifestation="m0")
    service = CitationReadService(FakeReader([_assertion("a", evidence=[citation])]), ChainReader())
    result = service.get_assertion_citations("a", "internal")
    assert result is not None
    assert result[0].text_gate.status == expected
    assert result[0].quoted_text == ("Synthetic passage." if expected == "OPEN" else None)


def test_citations_keep_evidence_order_and_byte_locators():
    first = _citation("citation.first")
    second = _citation("citation.second").model_copy(
        update={"start_byte": 2, "end_byte": 5, "content_digest": "2" * 64}
    )
    assertion = _assertion("a", evidence=[second, first])
    service = CitationReadService(FakeReader([assertion]), FakeReader([_manifestation()]))
    result = service.get_assertion_citations("a", "internal")
    assert result is not None
    assert [item.id for item in result] == [second.id, first.id]
    for item, citation in zip(result, (second, first), strict=True):
        assert (item.start_byte, item.end_byte, item.content_digest) == (
            citation.start_byte, citation.end_byte, citation.content_digest
        )


@pytest.mark.parametrize("export", (True, False))
def test_citation_dto_copies_every_field(export):
    citation = Citation(
        id="citation.other", manifestation_id="manifestation.other", content_digest="2" * 64,
        start_byte=2, end_byte=5, human_anchor=HumanAnchor(page="2", section="Synthetic"),
        quoted_text="Another synthetic passage.", language="fr", temporal_answer="established",
        recorded_at="1970-01-01T00:00:00Z", work="Another work", edition="Another edition",
        rights_class="PUBLIC_DOMAIN", public_export_allowed=export,
    )
    assertion = _assertion("a", evidence=[citation])
    manifestation = _manifestation("manifestation.other", rights="PUBLIC_DOMAIN")
    result = CitationReadService(FakeReader([assertion]), FakeReader([manifestation])).get_assertion_citations(
        "a", "internal"
    )
    assert result is not None
    assert len(result) == 1
    dto = result[0]
    for field in CitationDTO.model_fields:
        if field == "text_gate":
            assert dto.text_gate.status == ("OPEN" if export else "WITHHELD")
            assert dto.text_gate.reason is None
        elif field == "quoted_text":
            assert dto.quoted_text == (citation.quoted_text if export else None)
        else:
            assert getattr(dto, field) == getattr(citation, field)
    assert dto.public_export_allowed == export


def test_citation_dto_values_come_from_the_citation():
    citation = _citation(
        "citation.a", rights="LICENSED", language="it", work="Synthetic work B",
        edition="Synthetic edition B", temporal_answer="established",
    )
    service = CitationReadService(
        FakeReader([_assertion("a", evidence=[citation])]), FakeReader([_manifestation()])
    )
    result = service.get_assertion_citations("a", "internal")
    assert result is not None
    assert result[0].text_gate.status == "WITHHELD"
    assert result[0].quoted_text is None
    for field in ("rights_class", "language", "work", "edition", "temporal_answer"):
        assert getattr(result[0], field) == getattr(citation, field)


def test_assertion_dto_copies_aliases_and_supersedes():
    assertion = _assertion("a").model_copy(
        update={"aliases": ("Synthetic alias",), "supersedes": "assertion.previous"}
    )
    result = AssertionReadService(FakeReader([assertion])).get_assertion("a", "internal")
    assert result is not None
    assert result.aliases == assertion.aliases
    assert result.supersedes == assertion.supersedes


def test_assertion_dto_copies_visibility_rights_and_export():
    assertion = _assertion("a", visibility="public_allowed", rights="LICENSED", export=True)
    result = AssertionReadService(FakeReader([assertion])).get_assertion("a", "internal")
    assert result is not None
    assert result.visibility == "public_allowed"
    assert result.rights_class == "LICENSED"
    assert result.public_export_allowed is True


def test_assertion_dto_copies_provenance_and_temporal():
    provenance = Provenance(defaulted_at_import=("temporal",))
    temporal = Temporal(temporal_answer="established")
    recorded_at = "2001-02-03T04:05:06Z"
    assertion = _assertion(
        "a", provenance=provenance, temporal=temporal, recorded_at=recorded_at
    )
    result = AssertionReadService(FakeReader([assertion])).get_assertion("a", "internal")
    assert result is not None
    assert result.provenance == provenance
    assert result.temporal == temporal
    assert result.recorded_at == recorded_at


def test_reads_are_live_across_store_changes():
    assertions = FakeReader([_assertion("a")])
    manifestations = FakeReader([_manifestation()])
    assertion_service = AssertionReadService(assertions)
    citation_service = CitationReadService(assertions, manifestations)
    assert assertion_service.get_assertion("a", "internal") is not None
    first = citation_service.get_assertion_citations("a", "internal")
    assert first is not None
    assert first[0].text_gate.status == "OPEN"
    head = _manifestation("manifestation.head", sha256="2" * 64)
    manifestations._records[head.id] = head
    manifestations._successors["manifestation.synthetic"] = head.id
    second = citation_service.get_assertion_citations("a", "internal")
    assert second is not None
    assert second[0].text_gate.status == "WITHHELD"
    assertions._successors["a"] = "a.rev2"
    assert assertion_service.get_assertion("a", "internal") is None


def test_record_content_changes_are_read_live():
    assertions = FakeReader([_assertion("a")])
    manifestations = FakeReader([_manifestation()])
    assertion_service = AssertionReadService(assertions)
    citation_service = CitationReadService(assertions, manifestations)

    assert assertion_service.get_assertion("a", "internal") is not None
    first = citation_service.get_assertion_citations("a", "internal")
    assert first is not None
    assert first[0].text_gate.status == "OPEN"

    manifestations._records["manifestation.synthetic"] = _manifestation(export=False)
    second = citation_service.get_assertion_citations("a", "internal")
    assert second is not None
    assert second[0].text_gate.status == "WITHHELD"

    assertions._records["a"] = _assertion("a", visibility="quarantine")
    assert assertion_service.get_assertion("a", "internal") is None
    assert citation_service.get_assertion_citations("a", "internal") is None


def test_withheld_text_never_reaches_logs(caplog):
    caplog.set_level(logging.DEBUG)
    passage = "Withheld synthetic passage."
    citation = _citation("citation.a", export=False, quoted=passage)
    service = CitationReadService(
        FakeReader([_assertion("a", evidence=[citation])]), FakeReader([_manifestation()])
    )
    result = service.get_assertion_citations("a", "internal")
    assert result is not None
    assert result[0].text_gate.status == "WITHHELD"
    assert result[0].quoted_text is None
    assert passage not in caplog.text


def test_dto_carries_no_field_outside_the_contract():
    assert set(CitationDTO.model_fields) == {
        "id", "manifestation_id", "content_digest", "start_byte", "end_byte",
        "human_anchor", "text_gate", "quoted_text", "rights_class",
        "public_export_allowed", "language", "work", "edition", "temporal_answer",
    }
    assert set(AssertionDTO.model_fields) == {
        "id", "statement", "predicate", "participants", "claim_type", "reading_layer",
        "grounding_mode", "axes", "noetic_facet", "evidence", "provenance", "temporal",
        "recorded_at", "status", "interpretation_boundary", "visibility", "rights_class",
        "public_export_allowed", "aliases", "supersedes",
    }
    for model in (AssertionDTO, CitationDTO):
        for field in model.model_fields:
            assert not any(word in field for word in ("score", "confidence", "truth", "rank", "weight"))
    with pytest.raises(pydantic.ValidationError):
        TextGateDTO(status="OTHER", reason=None)
    for reader in (AssertionReader, ManifestationReader):
        assert {name for name in vars(reader) if not name.startswith("_")} == {"get", "successor"}


def test_write_capable_readers_are_refused():
    class InsertReader:
        def get(self, id):
            return None

        def successor(self, id):
            return None

        def insert(self, record):
            pass

    class SupersedeReader:
        def get(self, id):
            return None

        def successor(self, id):
            return None

        def supersede(self, id, record):
            pass

    class InstanceReader:
        def __init__(self):
            self.get = lambda id: None

        def get(self, id):
            return None

        def successor(self, id):
            return None

    class InheritedWriter(_AppendOnlyRepository):
        def get(self, id):
            return None

        def successor(self, id):
            return None

    class DynamicReader:
        def __dir__(self):
            return ["get", "successor"]

        def get(self, id):
            return None

        def __getattr__(self, name):
            if name == "successor":
                return lambda id: None
            raise AttributeError(name)

    good = FakeReader([])
    for reader in (
        InsertReader(), SupersedeReader(), InstanceReader(), DynamicReader(),
        object.__new__(InheritedWriter),
        object.__new__(AssertionRepository), object.__new__(ManifestationRepository),
    ):
        with pytest.raises(TypeError, match="query-only reader"):
            AssertionReadService(reader)
        with pytest.raises(TypeError, match="query-only reader"):
            CitationReadService(reader, good)
        with pytest.raises(TypeError, match="query-only reader"):
            CitationReadService(good, reader)
    AssertionReadService(good)
    CitationReadService(good, FakeReader([]))


def test_services_do_not_reach_a_writer():
    assert "persistence" not in inspect.getsource(read_services_module)
    for reader in (AssertionReader, ManifestationReader):
        assert not hasattr(reader, "insert")
        assert not hasattr(reader, "supersede")
    assertion = _assertion("a")
    manifestation = _manifestation()
    assertion_before = assertion.model_dump()
    manifestation_before = manifestation.model_dump()
    assertions = FakeReader([assertion])
    manifestations = FakeReader([manifestation])
    AssertionReadService(assertions).get_assertion("a", "internal")
    CitationReadService(assertions, manifestations).get_assertion_citations("a", "internal")
    assert assertion.model_dump() == assertion_before
    assert manifestation.model_dump() == manifestation_before


def test_read_services_never_imports_persistence_transitively():
    def find_spec(name):
        try:
            return importlib.util.find_spec(name)
        except (ImportError, AttributeError, ValueError):
            return None

    pending = ["holomind.api.services.read_services"]
    seen = set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        assert name != "holomind.persistence" and not name.startswith("holomind.persistence.")
        spec = find_spec(name)
        assert spec is not None and spec.origin is not None
        package = name if spec.submodule_search_locations is not None else name.rpartition(".")[0]
        parent = name.rpartition(".")[0]
        if parent:
            pending.append(parent)
        tree = ast.parse(Path(spec.origin).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                targets = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    base = importlib.util.resolve_name("." * node.level + base, package)
                targets = [base]
                for alias in node.names:
                    candidate = f"{base}.{alias.name}"
                    if base.startswith("holomind") and alias.name != "*" and find_spec(candidate):
                        targets.append(candidate)
            else:
                continue
            pending.extend(target for target in targets if target == "holomind" or target.startswith("holomind."))
