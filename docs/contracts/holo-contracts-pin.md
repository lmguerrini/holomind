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

What HoloMind produces against this pin: `ArtifactSpecificationV1` (the only boundary towards HoloGenesis; no execution
values) and `GraphSnapshotV1` (public-safe, verified). `parse` is typing, not admission: a document that parses is not
thereby accepted. Any change a HoloMind need would require in a contract shape or vocabulary member goes to the
holo-contracts change process; it is never forked locally.
