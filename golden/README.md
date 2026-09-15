# golden/

Golden queries: a registry (`queries.json`) of questions with `expected` and `forbidden` outcomes written from
independent reading, and the recorded results the gate script (`scripts/golden_gates.py`) reads. `NOT_RUN` never
counts as a pass, a result for an unknown id is refused, and a claimed pass with forbidden hits is a failure; evaluating
a recorded answer against `expected` and `forbidden` arrives together with the retrieval that produces answers.
