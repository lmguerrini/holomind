"""The hybrid retrieval index migration is included in the immutable migration bundle."""

import hashlib

from holomind.persistence.migrate import MIGRATION_MANIFEST, MIGRATIONS_DIR, precondition_block


def test_0010_manifest_digest_and_precondition() -> None:
    path = MIGRATIONS_DIR / "0010_passage_index.sql"
    assert MIGRATION_MANIFEST[path.stem] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert precondition_block(path.read_text(encoding="utf-8")).startswith("do $$")
