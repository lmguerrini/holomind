# Lens-runtime golden fixtures

All material here is synthetic. `fixtures.json` carries one seed of seven synthetic assertions over four
synthetic traditions -- Pythagorean ratio claims (`pythagorean-fifth-fourth`), Lullian figure claims
(`lullian-bonitas-magnitudo`), Yi Jing trigram claims (`yijing-qian-kun`) and Brunian wheel claims
(`brunian-a-b`) -- plus one approved, academically grounded `Correspondence`-like assertion spanning the
Pythagorean and Lullian traditions (`correspondence-fifth-bonitas`) and two non-approved (`status:
candidate`) rows that never become evidence under any mode: `non-approved-octave-gloria`, whose
participants span *both* the Pythagorean and Lullian traditions (excluded from either lens's own reading
by the ownership rule, whatever its status), and `non-approved-single-tradition`, whose participants
(`ratios.unison`, `ratios.tone`) sit entirely inside one tradition -- the row
`tests/unit/mathesis/test_one_seed_n_lenses.py` uses to prove that status alone, not tradition span, is
what keeps a non-approved assertion out of activation and out of provenance.

Each approved assertion's citation carries a `content_digest` computed from a pinned synthetic master
recorded under `masters` (keyed by citation id): `start_byte`/`end_byte` delimit `quoted_text` exactly
within that master, byte for byte. `test_one_seed_n_lenses.py` re-encodes each master, slices it, and
compares, then reads the same range back through a `MasterBlobReader` over a temporary store it builds
from the fixture -- the same verification `approve()` runs on a real citation.

`expected` records: which lenses activate over the seed and why (`active_lenses`), the four lenses'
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
