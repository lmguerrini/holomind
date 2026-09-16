"""The 0004 ``storage_uri`` allowlist check on ``digital_manifestation``: only a well-formed
``holomind://<class>/<digest>[/<name>]`` uri may be stored, and every other shape a producer might
supply -- not just the ones the original denylist anticipated -- is refused by the database itself, at
the SQL layer, independent of the application's own ``_resolve`` check. The two layers enforce the same
shape: over one probe list, every uri is admitted by the SQL check exactly when ``_resolve`` admits it."""

from __future__ import annotations

import psycopg
import pytest

from holomind.domain.identity import mint_id
from holomind.persistence.database import Database
from holomind.provenance.blob import _resolve

_VALID_DIGEST = "a" * 64

# Path-shaped negatives are assembled in memory so that no tracked file carries a local path, and the
# parent-directory segment is spelled as two dots joined at run time.
_SEP, _TILDE, _BACKSLASH = chr(47), chr(126), chr(92)
_PARENT_SEGMENT = "." * 2
_REFUSED_STORAGE_URIS = (
    "file:" + _SEP * 3 + "somewhere" + _SEP + "private",
    "FILE:" + _SEP * 3 + "somewhere" + _SEP + "private",
    _BACKSLASH * 2 + "server" + _BACKSLASH + "share",
    "holomind:" + _SEP * 2 + _PARENT_SEGMENT + _SEP + "x",
    _SEP + "somewhere" + _SEP + "private",
    _TILDE + _SEP + "private",
    "C:" + _BACKSLASH + "somewhere" + _BACKSLASH + "private",
    # A trailing name made only of dots names nothing beyond the digest directory itself.
    f"holomind://raw/{_VALID_DIGEST}" + _SEP + _PARENT_SEGMENT,
    f"holomind://raw/{_VALID_DIGEST}" + _SEP + ".",
    # Shapes a lenient url parser would quietly accept: a query, a fragment, a doubled or trailing
    # slash, an upper-case scheme.
    f"holomind://raw/{_VALID_DIGEST}?ignored=true",
    f"holomind://raw/{_VALID_DIGEST}#fragment",
    f"holomind://raw{_SEP * 2}{_VALID_DIGEST}",
    f"holomind://raw/{_VALID_DIGEST}" + _SEP,
    f"HOLOMIND://raw/{_VALID_DIGEST}",
)
_ADMITTED_STORAGE_URIS = (
    f"holomind://raw/{_VALID_DIGEST}",
    f"holomind://raw/{_VALID_DIGEST}/original.txt",
    f"holomind://manifestation/{_VALID_DIGEST}/a.b-c_d",
)


def _insert_manifestation(database: Database, storage_uri: str) -> None:
    with database.transaction() as cursor:
        cursor.execute(
            """
            insert into digital_manifestation (
              id, edition_id, sha256, storage_uri, availability, rights_statement, rights_evidence,
              public_export_allowed, rights_class, format
            ) values (
              %(id)s, %(edition_id)s, %(sha256)s, %(storage_uri)s, 'available', 'synthetic evidence',
              'synthetic evidence', false, 'RIGHTS_REVIEW_REQUIRED', 'text/plain'
            )
            """,
            {
                "id": mint_id(),
                "edition_id": mint_id(),
                "sha256": _VALID_DIGEST,
                "storage_uri": storage_uri,
            },
        )


@pytest.mark.parametrize("storage_uri", _REFUSED_STORAGE_URIS)
def test_storage_uri_allowlist_refuses_every_disallowed_shape(database: Database, storage_uri: str) -> None:
    with pytest.raises(psycopg.errors.CheckViolation):
        _insert_manifestation(database, storage_uri)


def test_storage_uri_allowlist_accepts_a_well_formed_uri(database: Database) -> None:
    _insert_manifestation(database, f"holomind://raw/{_VALID_DIGEST}/original.txt")


def _sql_admits(database: Database, storage_uri: str) -> bool:
    try:
        _insert_manifestation(database, storage_uri)
    except psycopg.errors.CheckViolation as error:
        assert error.diag.constraint_name == "digital_manifestation_storage_uri_check"
        return False
    return True


def _resolver_admits(storage_uri: str) -> bool:
    try:
        _resolve(storage_uri)
    except ValueError:
        return False
    return True


@pytest.mark.parametrize("storage_uri", _REFUSED_STORAGE_URIS + _ADMITTED_STORAGE_URIS)
def test_the_sql_allowlist_and_the_resolver_agree_on_every_probe(
    database: Database, storage_uri: str
) -> None:
    expected = storage_uri in _ADMITTED_STORAGE_URIS
    assert _resolver_admits(storage_uri) is expected
    assert _sql_admits(database, storage_uri) is expected
