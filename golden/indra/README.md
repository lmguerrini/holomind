# Indra minimum golden fixtures

All material here is synthetic and path-free. `fixtures.json` carries a canon of six approved
assertions over two synthetic traditions -- Pythagorean ratios (`pythagorean`) and Lullian Figure A
(`lull`) -- plus one non-approved (`status: candidate`) row that must never count as evidence, a bridge,
or a relation, whatever it otherwise looks like.

`assertion.golden.indra-fifth-fourth` and `assertion.golden.indra-fourth-octave` chain
`ratios.fifth -> ratios.fourth -> ratios.octave` within the Pythagorean tradition, both stated at the
literal reading layer. `assertion.golden.indra-bridge` is the one approved, academically grounded
`corresponds_to` assertion spanning `ratios.fifth` and `figure_a.bonitas` -- the sole grounded bridge in
this canon, stated at a non-literal reading layer, so a mode narrowed to `SOURCE_LITERAL` excludes it.
`assertion.golden.indra-bonitas-magnitudo` continues on the Lullian side. `ratios.octave` reaches the
Lullian tradition on its own, but only through `assertion.golden.indra-octave-magnitudo-opposes` (an
`opposes` relation) and `assertion.golden.indra-fourth-magnitudo-non-academic-correspondence` (a
`corresponds_to` relation whose grounding is `symbolic_analogical`, not `academic`) -- neither grounds
anything, so `ratios.octave` has no cross-domain facet of its own.

`assertion.golden.indra-candidate-bridge` looks exactly like a second bridge between `ratios.octave` and
`figure_a.bonitas` -- approved-shaped predicate, academic grounding -- except its own `status` is
`candidate`. `tests/unit/retrieval/test_golden_indra.py` loads this canon into an isolated schema
through the real `AssertionCandidateRepository`/`ReviewDecisionRepository`/`AssertionRepository` (the
same approval path `tests/unit/persistence/test_approved_assertion_guard.py` exercises), leaving this one
row at `candidate` on purpose, and proves it is invisible to every computation over the canon.

No digest is pinned in this fixture: every expected bundle, path and key is recomputed by the tests
themselves from a live run against the loaded canon, never copied from a stored value. The adjacent
sha256 manifest pins the bytes of every file in this directory, this one included.
