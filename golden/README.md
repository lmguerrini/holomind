# golden/

Golden queries: a registry (`queries.json`) of questions with `expected` and `forbidden` outcomes written from
independent reading, and recorded results (`results.json`) the gate script (`scripts/golden_gates.py`) reads. `NOT_RUN`
never counts as a pass, a result for an unknown id is refused, and a claimed pass with forbidden hits is a failure.

`results.json` is produced only by `scripts/run_golden_queries.py`, using `HOLOMIND_TEST_DSN` (the dedicated
non-5432 test database). The runner creates a throwaway schema, admits the synthetic CAP-006 witnesses, persists
CAP-007 derivatives, indexes them with `HashingBackend`, and evaluates every registered query through hybrid search.
Never create or edit the results file by hand. Regenerate it after an intentional retrieval or fixture change, then run
`scripts/golden_gates.py` to inspect the recorded outcomes.

CAP-008 registers factual, provenance, and negative-epistemic retrieval gates. Their test-only synthetic
corpus is assembled at test time; the registry records outcomes and logical fixture identifiers, never passages.
