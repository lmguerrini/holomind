# holo-contracts pin

HoloMind consumes the shared contracts at an exact version and revision. Both are verified before every increment of work;
the pin changes only through a recorded decision, never by editing the contracts to fit HoloMind.

| Field | Value |
|---|---|
| package | holo-contracts |
| version | 1.0.0 |
| revision | 7c6aee418b4a52500a90032a74704624b43d12ba |
| consumed | JSON Schema 2020-12 sources, the vocabularies, the generated Python and TypeScript types, the verifier, the compatibility fixtures |
| location | the sibling checkout named by the private variable `HOLOCONTRACTS_ROOT` (see `.env.example`); no path is recorded here |
| recorded pin | `contracts/PIN.json` |

`sh scripts/contracts_install.sh --check` verifies the checkout named by `HOLOCONTRACTS_ROOT` against the revision and
version the script itself carries (and that the working tree is clean) without changing it; a test pins those constants
to `contracts/PIN.json`, so the two never drift apart. Run the script without `--check` to also make `holo_contracts`
importable from the pinned checkout.

What HoloMind produces against this pin: `ArtifactSpecificationV1` (the only boundary towards HoloGenesis; no execution
values) and `GraphSnapshotV1` (public-safe, verified). `parse` is typing, not admission: a document that parses is not
thereby accepted. Any change a HoloMind need would require in a contract shape or vocabulary member goes to the
holo-contracts change process; it is never forked locally.

## Consumption policy

Adoption of a new contracts version happens only at a boundary between increments of work and passes an integration
gate. The pin never changes silently. `parse` provides typing; admission is `validate`.

## Compatibility suite

The Python suite is `tests/contract`; the TypeScript suite is `tests/contract/contracts.test.mjs`. The TypeScript
suite's validator is compiled output the checkout git-ignores, so it is admitted by content rather than by checkout
cleanliness: `contracts/TS_BUILD.json` records the sha256 of every file a reproducible build of the pinned revision
produces, and `scripts/contracts_ts_attest.sh` reproduces that build to prove the checkout's own `typescript/dist/`
still matches it.
