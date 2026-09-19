# Indra minimum golden fixtures

All material here is synthetic and path-free. `fixtures.json` carries a canon of ten approved
assertions -- two Pythagorean-ratio relations, two approved Correspondence bridges (one academic, one
not) spanning the Pythagorean (`pythagorean`) and Lullian Figure A (`lull`) registry traditions, one
further Lullian relation, and the four-node cycle of ordinary, non-registry Concept nodes below, ten
rows in total, never fourteen -- plus one non-approved (`status: candidate`) row that must never count
as evidence, a bridge, or a relation, whatever it otherwise looks like.

`assertion.golden.indra-fifth-fourth` and `assertion.golden.indra-fourth-octave` chain
`ratios.fifth -> ratios.fourth -> ratios.octave` within the Pythagorean tradition, both stated at the
literal reading layer -- also a derivable seed-to-target walk for `derive_path`. `assertion.golden.indra-bridge`
is the one approved, academically grounded `corresponds_to` assertion spanning `ratios.fifth` and
`figure_a.bonitas` -- the sole *academically* grounded bridge in this canon, stated at a non-literal
reading layer, so a mode narrowed to `SOURCE_LITERAL` excludes it. `assertion.golden.indra-bonitas-magnitudo`
continues on the Lullian side. `ratios.octave` reaches the Lullian tradition two ways: directly, through
its own `assertion.golden.indra-octave-magnitudo-opposes` (an `opposes` relation, which never grounds a
bridge whatever its own grounding), and two hops away, through `assertion.golden.indra-fourth-octave`, by
`ratios.fourth`'s own `assertion.golden.indra-fourth-magnitudo-non-academic-correspondence` (a
`corresponds_to` relation naming `ratios.fourth` and `figure_a.magnitudo`, not `octave` itself, whose
grounding is `symbolic_analogical`, not `academic`) -- since the bridge gate no longer requires academic
grounding, this second, more distant relation grounds a noetic bridge once a mode admits it and the walk
reaches two hops deep, the positive proof that a non-academic Correspondence discovered through another
node's own relation can still ground.

`assertion.golden.indra-concept-alpha-beta`, `assertion.golden.indra-concept-beta-gamma`,
`assertion.golden.indra-concept-gamma-delta` and `assertion.golden.indra-concept-delta-alpha` join four
ordinary Concept-shaped nodes into a cycle -- `concept.golden.alpha -> concept.golden.beta ->
concept.golden.gamma -> concept.golden.delta -> concept.golden.alpha` -- none of them registry-shaped (no
`hm.` prefix), demonstrating that an arbitrary node kind can still be a portal: `concept.golden.alpha`
co-occurs with `work.golden.concordance` (a canonical `Work` row the loading test inserts directly) in
the first relation, giving `resolve_contexts` a non-empty context to report even though the node resolves
no registry family. The seed's own first hop already reaches its two direct neighbours in the cycle,
`beta` and `delta`; `gamma`, opposite the seed, is two hops away either way round and is what a first
`expand_bundle` call actually discovers, while a second call from `gamma` discovers nothing new -- both
of its own relations loop back to already-reached nodes -- and marks each as a cycle rather than
re-queuing it.

`assertion.golden.indra-candidate-bridge` looks exactly like a third bridge between `ratios.octave` and
`figure_a.bonitas` -- approved-shaped predicate, academic grounding -- except its own `status` is
`candidate`. `tests/unit/retrieval/test_golden_indra.py` loads this canon into an isolated schema
through the real `AssertionCandidateRepository`/`ReviewDecisionRepository`/`AssertionRepository` (the
same approval path `tests/unit/persistence/test_approved_assertion_guard.py` exercises), leaving this one
row at `candidate` on purpose, and proves it is invisible to every computation over the canon.

No digest is pinned in this fixture: every expected bundle, path and key is recomputed by the tests
themselves from a live run against the loaded canon, never copied from a stored value. The adjacent
sha256 manifest pins the bytes of every file in this directory, this one included.
