# golden/

Golden queries: a registry (`queries.json`) of questions with `expected` and `forbidden` outcomes written from
independent reading, and recorded results (`results.json`) the gate script (`scripts/golden_gates.py`) reads. `NOT_RUN`
never counts as a pass, a result for an unknown id is refused, and a claimed pass with forbidden hits is a failure. A
recorded `PASS` is itself only accepted when its `conditions` carry a non-empty `index_fingerprint`, a non-empty
`corpus_revision_digest` and an integer `k`; anything short of that is reported `NOT_RUN`, never taken at its word.
The `assertion-or-truth-score` marker is evaluated, not assumed: it is emitted from the hit model's own field names
(any field whose name contains `truth`, `assertion`, `confidence` or `score` other than `fused_score`), so a future
field on a hit trips the gate without anyone updating this file.

`results.json` is produced only by `scripts/run_golden_queries.py`, using `HOLOMIND_TEST_DSN` (the dedicated
non-5432 test database). The runner creates a throwaway schema, admits the synthetic witnesses through the corpus adapters, persists
their passage derivatives, indexes them with `HashingBackend`, and evaluates every registered query through hybrid search.
Never create or edit the results file by hand. Regenerate it after an intentional retrieval or fixture change, then run
`scripts/golden_gates.py` to inspect the recorded outcomes.

The retrieval golden gates register factual, provenance, and negative-epistemic queries. Their test-only synthetic
corpus is assembled at test time; the registry records outcomes and logical fixture identifiers, never passages.
