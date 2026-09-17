from __future__ import annotations

from holomind.corpus.registry import ManifestationRecord, SourceRecord, to_contract_manifest


def test_source_manifest_projection_validates_with_pinned_contracts(canonical_registry_factory) -> None:
    import holo_contracts

    manifestation = ManifestationRecord(
        manifestation_id="hm.manifestation.contract-source",
        repository="example",
        repository_id="source-1",
        landing_page="https://example.invalid/source-1",
        preferred_formats=("text",),
        availability="AVAILABLE",
        rights_statement="project-owned source",
        rights_evidence="rights-record-1",
        rights_class="ORIGINAL",
        public_export_allowed=True,
        asset_class="text",
        sha256="a" * 64,
    )
    record = SourceRecord(
        source_id="hm.source.contract-source",
        work="Contract source",
        edition="Edition",
        tier="TIER_0",
        status="ACTIVE",
        manifestations=(manifestation,),
    )
    record, registry = canonical_registry_factory(record)
    document = to_contract_manifest(
        (record,), "hm.manifest.contract-source", "HOLOMIND", "2026-09-16T00:00:00Z", registry=registry
    )
    assert holo_contracts.validate(document, "source_manifest_v1") == []
