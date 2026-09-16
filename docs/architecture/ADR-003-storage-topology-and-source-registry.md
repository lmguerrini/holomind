# ADR-003: Storage topology and source registry

## Context

Source bytes are immutable evidence, while source descriptions must remain useful when a data volume is not mounted or an acquisition has not occurred.

## Decision

Bytes use logical locators in the form `holomind://<class>/<sha256>[/<name>]`. The supported classes are `raw`, `derived`, `quarantine`, and `archive`. The optional name is a label; the physical object is always named solely by its digest beneath the configured data root. Moving that root therefore preserves every locator and record.

The source registry is an immutable, strict set of source and manifestation records. A manifestation that states a digest also states both a rights statement and rights evidence. Registry data may omit facts that the source material does not state; an export that requires missing bibliographic facts is refused rather than filled in.

Availability is distinct from rights and identity. `AVAILABLE` means the digest-named object is readable. `SOURCE_BLOB_OFFLINE` means the configured root or class cannot be read. `NOT_ACQUIRED` means the storage topology is present but the object is absent. `UNKNOWN` means no root is configured.

Interim manifest comparison is pure. Equal source identity, digest, and rights class may propose canonical authority. An unknown source stays unmatched, and any digest or rights disagreement remains visible without a resolution.

The registry also persists, append-only, in the tables ADR-002 already governs. `source_record` and `manifestation_record` follow the same pattern as every canonical table there: `id`/`supersedes` under the identifier class, a `record` jsonb column holding the registry record whole, `recorded_at` stamped by the server, and the same three guards (update and delete refused, truncate refused, a forged `recorded_at` replaced). Neither `SourceRecord` nor `ManifestationRecord` carries `id`, `supersedes` or `recorded_at` fields of its own — they are storage-independent by design — so `holomind.corpus.persistence` maps `source_id`/`manifestation_id` to the row's `id` and treats the row's bookkeeping columns as exactly that, bookkeeping, never part of the record a caller gets back. A manifestation persisted on its own also names the `source_record` it belongs to, since the registry record itself only ever addresses one as an entry of its source's `manifestations` tuple; that reference is a real foreign key and is checked, by name, against the store before the insert, the same way every other reference with no foreign key behind it is checked elsewhere in this schema. `storage_uri` and `sha256`, when a manifestation states them, are checked against the same allowlist and 64-hex shape `digital_manifestation`'s own columns carry.

## Consequences

The provenance reader and raw writer share one physical object layout. Registry records serialize as ordinary JSON values without requiring a persistence backend. Contract exports remain deliberately narrow and reject incomplete required facts. The pinned source-manifest contract carries a manifestation digest in `locator.content_digest`, plus repository identifiers and rights fields, but has no fields for a registry repository label, asset class, or source status. Those registry-only facts are intentionally not reconstructed by the contract reader.
