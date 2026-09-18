# Lens-runtime golden fixtures

All material here is synthetic. `fixtures.json` carries one seed of four synthetic assertions over two
synthetic traditions -- Pythagorean ratio claims (`pythagorean-fifth-fourth`) and Lullian figure claims
(`lullian-bonitas-magnitudo`) -- plus one approved, academically grounded `Correspondence`-like assertion
spanning both traditions (`correspondence-fifth-bonitas`) and one non-approved row
(`non-approved-octave-gloria`) that touches both traditions' primitives but never becomes evidence.

`expected` records: which lenses activate over the seed and why (`active_lenses`), the two lenses'
projections (`projections`, keyed by lens id: disjoint `provenance`, disjoint `preferred_entities`, and
different `relation_families` -- no merged facet, no invented bridge), and two sha256 digests
(`plan_trace_digest`, `projection_diffs_digest`) of the canonical-JSON plan trace and projection diffs a
real run of the runtime against this seed produces. `tests/unit/mathesis/test_one_seed_n_lenses.py`
recomputes both from a real run, writes them to a temporary directory, and compares the recomputed
digests against these recorded ones -- so the evidence is checked byte for byte without any path
appearing in the test itself.

`negative_cases` names the refusal rule and the scenario for each of the four negative oracles built
from this same seed: a lens writing canon (L3), a plan without an activation reason (L1), a merged
cross-tradition identity claim lacking the seed's own Correspondence (L5, naming the assertion id that
would ground it), and a projection that raised or lowered an assertion's own epistemic axis (L4). The
adjacent sha256 manifest pins the bytes of every file in this directory, this one included.
