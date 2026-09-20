# Graph snapshot golden fixtures

All material here is synthetic and path-free. `fixtures.json` carries a canon of five approved
assertions and one non-approved (`status: candidate`) row over a Yi Jing figure chain
(`trigrams.qian -> trigrams.kun -> trigrams.zhen`), plus a pair of the admitted lines
(`lines.yin`, `lines.yang`) reached only through a wholly private-only assertion, isolated from the
exportable cluster. The canon is deliberately built on the Yi Jing tradition rather than the
Pythagorean one: `tests/unit/retrieval/test_golden_indra.py` already owns `ratios.fifth`/`fourth`/
`octave` in the same shared test schema and pins an exact cross-domain-facet count over them, so this
fixture set never touches those same real ids.

`assertion.golden.snapshot-qian-context` is the one n-ary relation (three participants: `trigrams.qian`,
the canonical `work.golden.snapshot-treatise` row and the canonical `tradition.golden.snapshot-changes`
row), exercising `n_ary_configuration_ref` and its own pairwise edges; `assertion.golden.snapshot-qian-kun`
carries two citations, one public and one naming the private manifestation, so a public-safe projection
keeps the assertion (one exportable citation survives) while omitting and counting the private one;
`assertion.golden.snapshot-kun-zhen` continues the chain on public evidence alone. `assertion.golden.snapshot-bridge`
is the one approved, noetically grounded (`symbolic_analogical`, not academic) `corresponds_to` assertion
from `trigrams.qian` to the canonical `tradition.golden.snapshot-alchemical` row -- a cross-domain bridge
admitted under every mode that does not require academic grounding. `assertion.golden.snapshot-yin-yang-private`
is marked `public_export_allowed: true` on the assertion itself, yet its one and only citation names the
private manifestation: seeded from `yin` alone, a public-safe projection carries the seed and nothing
else, truthfully, with the omission counted twice (the citation, then the assertion it leaves with no
exportable evidence). `assertion.golden.snapshot-candidate-only` looks like a fourth relation (`zhen` to
`yin`, approved-shaped, `opposes`) except its own `status` is `candidate`; it must never surface as a
relation, a lens member, or a path node under any seed.

`assertion.golden.snapshot-kan-manifestation-cases` (`trigrams.kan` to `trigrams.gen`, isolated from
the qian-kun-zhen chain so seeding it never perturbs the recorded run above) carries four citations
exercising the manifestation-lineage and public-export-authorisation rules together: one names a
private manifestation later superseded by a public successor naming the same bytes (exported under the
successor's own id); one names a private manifestation superseded by a successor naming *different*
bytes (refused, never the same evidence); one names a manifestation the ordinary admission chain never
marks exportable, resolved instead through `fixtures/registry/public_export_authorisations.json`
(exported under its own original id, carrying the authorisation entry's own rights fields); and one
names a manifestation a *misdeclared* authorisation entry names the wrong `sha256` for (refused). Two of
the four citations survive; the other two are each counted once as omitted evidence.

`fixtures/registry/public_export_authorisations.json` is created here with only the two synthetic
entries this canon needs (`authorised_by: "synthetic golden canon"`); it names no real manifestation id
-- the project's own authorisation of real material belongs to that tracked file's own governance record,
never to this synthetic fixture set.

`expected_document.json`, `expected_run_record.json` and `expected_reference.json` are one recorded run
of `project_snapshot` over this canon (seed `trigrams.qian`, `layout_seed=7`, mode `COMPARATIVE`, one
curated and one derived path over the qian-kun-zhen chain) -- `tests/unit/projection/test_verify.py` and
`tests/unit/projection/test_projector.py` recompute every digest and key themselves from a live run
against the loaded canon, never trusting a value copied from this file. `negative_private_leak.json` and
`negative_mixed_producer.json` are single-defect mutations of that same document (a source reference
flipped to non-exportable; a producer flipped to `PLAN_B_CURATED` while still carrying a HoloMind run
reference), each with its own digest recomputed so the mutation is the verifier's only finding.
`fixtures/snapshots/index.json` registers all three under their own declared verdict
(`accept`/`refuse`), evaluated by `scripts/verify_snapshot_negative_controls.py`.

No digest is pinned as ground truth anywhere in this fixture set beyond what each file's own
`provenance.digest` already recomputes to; the adjacent sha256 manifest pins the bytes of every file in
this directory, this one included.

The `viewer/` directory beneath this one is the graph explorer's tracked bundle record over this same snapshot (its acceptance outcomes, stills and text equivalent), pinned by its own manifest of digests; the sha256 manifest here covers the files at this level only.
