"""A missing source blob degrades only the citation's provenance check; the canonical store itself is
unaffected, and a normalised query against it still succeeds while quote_lint reports the source offline."""

from __future__ import annotations

from pathlib import Path

import pytest

from holomind.persistence.database import Database
from holomind.persistence.repositories import CitationRepository
from holomind.provenance.blob import FilesystemBlobReader
from holomind.provenance.quote_lint import quote_lint


def _citation_fields(**overrides: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "content_digest": "0" * 64,
        "start_byte": 0,
        "end_byte": 10,
        "quoted_text": "Synthetic offline witness.",
        "language": "en",
        "temporal_answer": "undetermined",
        "recorded_at": "2026-01-01T00:00:00Z",
        "work": "Synthetic work",
        "edition": "Synthetic edition",
    }
    fields.update(overrides)
    return fields


def test_history_succeeds_while_quote_lint_reports_the_source_offline(
    database: Database, stored_manifestation_id: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    citations = CitationRepository(database)
    record = citations.insert(**_citation_fields(manifestation_id=stored_manifestation_id))

    chain = citations.history(record.id)
    assert [item.id for item in chain] == [record.id]
    assert citations.get(record.id) is not None

    unmounted_root = tmp_path / "unmounted"
    monkeypatch.setenv("HOLOMIND_DATA_ROOT", str(unmounted_root))

    result = quote_lint(record, FilesystemBlobReader())

    assert result.status == "SOURCE_BLOB_OFFLINE"
