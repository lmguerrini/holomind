# Corpus conventions

- **Registry first.** A source enters through the Source Registry with a manifest naming the repository, its record id,
  the landing page and preferred formats — never a fragile binary URL — and, for each manifestation, a SHA-256 digest,
  an availability state, a `rights_statement` with `rights_evidence`, an asset class and `public_export_allowed`.
- **Raw is immutable.** Downloaded bytes are content-addressed and never edited; derivations record their parent digest,
  the transformation and its parameters, and a derivation key that makes re-ingestion a no-op.
- **Rights are decided by people.** No automated step changes a rights class; public-domain status of a work never
  implies redistribution rights of a particular manifestation; uncertain material stays in quarantine and out of any
  public build.
- **Languages.** The original language is canonical; English is the operating bridge; a bridge translation made in the
  project is derived from an admitted original, marked as such, and never replaces the source.
- **Locations are logical.** Records carry `storage_uri` values; where the bytes physically live is private configuration.
- **Storage locators.** A locator has the form `holomind://<class>/<sha256>[/<name>]`, where the class is `raw`, `derived`, `quarantine`, or `archive`. The optional name is only a label; the digest names the stored object.
- **Availability.** `AVAILABLE` means the object is readable; `SOURCE_BLOB_OFFLINE` means the root or storage class cannot be read; `NOT_ACQUIRED` means the topology exists but the object is absent; `UNKNOWN` means no data root is configured.
