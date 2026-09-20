# HoloMind

HoloMind is the Knowledge & Meaning Engine of the HoloVision ecosystem: a canonical, storage-independent domain model
of works, editions, manifestations, passages, figures and commentaries; byte-range provenance with two time axes;
n-ary assertions and configurations with typed epistemic status; retrieval over PostgreSQL (full-text and vector);
a Mathesis layer of registries and topologies; interpretive lenses; a public-safe graph snapshot with its explorer;
and a deterministic producer of artifact specifications consumed by HoloGenesis through the shared holo-contracts.

**Status:** foundation build — the layout, the validation stack and the contracts pin are in place; the canonical
domain model, provenance, the corpus and registry adapters, the distiller pipeline, retrieval, the epistemic policy
layer, the mathesis layer's registries, topology library and lens runtime, the static graph snapshot projector,
and the artifact specification producer with its tracked golden specification are implemented. The
descriptions below state what each layer is for.

## Posture

- **Private-first, public-sane.** Every byte in this repository is written as if it were public: no credentials,
  no personal paths, no private scans, no rights-uncertain material, no conversation or workflow artifacts.
- **Provenance before convenience.** Raw sources are immutable and content-addressed; every citable claim resolves to a
  manifestation digest and a byte range; supersession is append-only.
- **Model before databases.** PostgreSQL is the canonical store; full-text and vector indexes and any graph database are
  projections behind ports and can be rebuilt.
- **No truth scalar.** Epistemic status is a set of typed axes with an explicit unknown; nothing here certifies an
  experience.

## Layout

```
src/holomind/
  domain/       canonical domain model and closed vocabularies
  persistence/  PostgreSQL migrations, repositories, projection events
  provenance/   locators, quote-lint, derivation keys, rights gate
  corpus/       source registry, acquisition adapters, normalisation, segmentation
  distiller/    workflow runtime port and the Athanor pipeline (candidates, validation, human review)
  retrieval/    lexical and vector ports, citation validator, retrieval modes
  mathesis/     registries of primitives, operators, topologies and lenses; lens runtime
  epistemic/    modes, facets, axes, bridge-refusal policy
  projection/   snapshot projector and public-safe filter
  spec/         artifact specification producer
  api/          read-only platform API (later)
ui/graph-explorer/   the first consumer of the graph snapshot; separately buildable
fixtures/ golden/ contracts/fixtures/   tracked test material (synthetic witnesses, golden queries, contract fixtures)
tests/ scripts/ docker/ docs/
```

Data (`data/raw`, `data/derived`, `data/quarantine`) and the archival volume live **outside** this tree and are addressed
only through logical `storage_uri` values; physical locations are private configuration (`.env`, see `.env.example`).

## Development

```
uv sync --python 3.12          # private environment in .venv
uv run python -m pytest tests/unit -q
npm --prefix ui/graph-explorer test
```

The database used by integration tests is a local PostgreSQL 17 with pgvector, started by `scripts/db_up.sh` from the
variables in `.env`; a test that needs the database fails explicitly when none is configured — it never skips.

The pinned shared contracts (`contracts/PIN.json`) are consumed from a sibling checkout named by `HOLOCONTRACTS_ROOT`
in `.env`. `sh scripts/contracts_install.sh --check` verifies that checkout against the revision and version the script
itself carries and that it is clean, and a test pins those constants to `contracts/PIN.json`; running it without
`--check` also makes `holo_contracts` importable from the pinned checkout.

## Contracts

HoloMind consumes the shared **holo-contracts** at an exact version and revision (see `docs/contracts/`) and emits
`ArtifactSpecificationV1` and `GraphSnapshotV1` exactly in the contract shapes; it never emits execution values.
Python and TypeScript compatibility suites replay the pinned fixtures against both validators.

## Licence

No licence is granted yet; this is a private repository pending a later publication decision.
