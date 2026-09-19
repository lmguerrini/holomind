"""The human-decision pause migration is included in the immutable migration bundle."""

import hashlib

from holomind.persistence.migrate import MIGRATION_MANIFEST, MIGRATIONS_DIR, precondition_block


def test_0012_manifest_digest_and_precondition() -> None:
    path = MIGRATIONS_DIR / "0012_human_decision_pause.sql"
    assert MIGRATION_MANIFEST[path.stem] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert precondition_block(path.read_text(encoding="utf-8")).startswith("do $$")
