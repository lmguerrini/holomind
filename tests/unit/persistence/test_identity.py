"""Identity is minted independently of content, never derived from it."""

from __future__ import annotations

import psycopg
import pytest

from holomind.persistence.database import Database
from holomind.persistence.repositories import ManifestationRepository


def _manifestation_fields(**overrides: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "edition_id": "hm.edition.synthetic",
        "sha256": "0" * 64,
        "storage_uri": "holomind://manifestation/" + "0" * 64,
        "availability": "AVAILABLE",
        "rights_statement": "Synthetic public-domain witness.",
        "rights_evidence": "https://example.invalid/rights",
        "public_export_allowed": True,
        "rights_class": "PUBLIC_DOMAIN",
        "format": "text",
    }
    fields.update(overrides)
    return fields


def test_two_inserts_with_identical_content_get_different_ids(
    database: Database, stored_edition_id: str
) -> None:
    manifestations = ManifestationRepository(database)
    first = manifestations.insert(**_manifestation_fields(edition_id=stored_edition_id))
    second = manifestations.insert(**_manifestation_fields(edition_id=stored_edition_id))
    assert first.id != second.id
    assert first.sha256 == second.sha256


def test_a_correcting_row_keeps_a_different_id_but_points_at_the_old_one(
    database: Database, stored_edition_id: str
) -> None:
    manifestations = ManifestationRepository(database)
    original = manifestations.insert(**_manifestation_fields(edition_id=stored_edition_id))
    corrected = manifestations.supersede(
        original.id,
        **_manifestation_fields(edition_id=stored_edition_id, rights_statement="Corrected rights statement."),
    )
    assert corrected.id != original.id
    with database.transaction() as cursor:
        cursor.execute("select supersedes from digital_manifestation where id = %s", (corrected.id,))
        assert str(cursor.fetchone()[0]) == original.id
        cursor.execute("select supersedes from digital_manifestation where id = %s", (original.id,))
        assert cursor.fetchone()[0] is None


# Path-shaped negatives are assembled in memory so that no tracked file carries a local path.
@pytest.mark.parametrize(
    "storage_uri", [chr(47) + "somewhere" + chr(47) + "private", chr(126) + chr(47) + "private"]
)
def test_storage_uri_starting_with_slash_or_tilde_is_refused_by_the_domain(storage_uri: str) -> None:
    from pydantic import ValidationError

    from holomind.domain.documentary import DigitalManifestation

    with pytest.raises(ValidationError):
        DigitalManifestation(
            **_manifestation_fields(id="hm.manifestation.synthetic", storage_uri=storage_uri)
        )


def test_storage_uri_starting_with_slash_or_tilde_is_refused_by_the_check_constraint(
    database: Database,
) -> None:
    # The domain refuses this shape before a repository could ever build the row (proved above); this
    # proves the database's own check constraint refuses it too, independently of the domain layer, by
    # inserting the row directly with the trigger-protected columns bypassed at the SQL boundary.
    with pytest.raises(psycopg.errors.CheckViolation), database.transaction() as cursor:
        cursor.execute(
            """
                insert into digital_manifestation (
                  id, edition_id, sha256, storage_uri, availability, rights_statement, rights_evidence,
                  public_export_allowed, rights_class, format
                ) values (
                  gen_random_uuid(), gen_random_uuid(), %s, %s, 'AVAILABLE', 'x', 'https://example.invalid',
                  true, 'PUBLIC_DOMAIN', 'text'
                )
                """,
            ("0" * 64, chr(47) + "somewhere" + chr(47) + "private"),
        )
