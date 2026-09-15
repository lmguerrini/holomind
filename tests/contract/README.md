# tests/contract

Compatibility suites that replay the shared `contracts/fixtures` against the pinned holo-contracts checkout: a Python
suite (this directory, run with `pytest`) through the installed `holo_contracts` package, and a TypeScript suite
(`contracts.test.mjs`, run with `node --test`) through the checkout's compiled validator
(`typescript/dist/src/validate.js`). Both suites prove the two validators agree with the fixture manifest's expected
outcomes; neither is a substitute for the other.

## Resolving the checkout

Both suites resolve the checkout the same way: the `HOLOCONTRACTS_ROOT` environment variable if set, otherwise the
`HOLOCONTRACTS_ROOT=` line in the repository's `.env` (see `.env.example`). Either suite fails explicitly, with a clear
message, when the checkout cannot be resolved, is not at the pinned revision and version, or is not clean — it never
skips; in the Python suite that check is a session-wide automatic fixture, so a single selected test is guarded too. `scripts/contracts_install.sh --check` verifies the same pin (revision, version, clean working tree) without
making any change to the checkout; run it before this suite to diagnose a misconfigured environment.

## Fixtures and manifest

`contracts/fixtures/FIXTURES.json` lists every fixture under `contracts/fixtures/<schema>_v1/{valid,invalid}/*.json`
with its schema, expected outcome (`accept` or `refuse`), and the closed set of witnesses it exercises (the properties
of the contracts that the fixture is evidence for). `contracts/fixtures/FIXTURES.sha256` pins the fixture bytes.
`graph_snapshot_v1` entries additionally carry a `verifier` outcome, checked against `tools/verify_snapshot.py` in the
checkout by `test_snapshot_verifier.py`.

## TypeScript distribution attestation

The TypeScript suite loads the checkout's compiled validator (`typescript/dist/src/validate.js`), but `typescript/dist/`
is git-ignored in the checkout, so checkout cleanliness says nothing about it. `contracts/TS_BUILD.json` is the tracked
attestation: the sha256 of every file a reproducible build of the pinned revision's tracked `typescript/` directory
produces, together with the locked compiler and runtime dependency versions. `contracts.test.mjs` refuses to load a
distribution whose transitive `require` closure is not listed in `TS_BUILD.json` with a matching digest, whose recorded
revision does not match the pin, whose `package-lock.json` versions do not match the recorded build, or whose installed
`node_modules/ajv` does not match it either. `scripts/contracts_ts_attest.sh` is the reproduction: it rebuilds the
pinned revision's `typescript/` in a scratch directory (symlinking in the checkout's own installed `node_modules`,
never installing), compares the result against `contracts/TS_BUILD.json` as an exact set, and then compares the
checkout's own `typescript/dist/` against the same manifest, again as an exact set. Run it whenever the checkout's TypeScript dependencies or
the pinned revision's `typescript/` sources change, before trusting the checkout's build again. `node --test` requires
Node.js 18 or later for `node:test`.
