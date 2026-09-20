# ADR-010: The artifact specification producer

## Context

Every layer before this one answers a question about the canon — what a seed's context contains,
which lens projections ran, what one mode's view admits, what a public graph snapshot may carry —
and each of them reports its own exclusions and its own derivation keys. None of them produces the
one document a generative consumer actually consumes: the pinned `artifact_specification_v1`, which
carries a direction's declared intent, its governed prohibitions, the evidence-backed assertions it
stands on, its quality axes and its provenance in a single closed shape. That document has to be
*produced*, not authored: derived wholly from the canonical state under one declared direction and
one resolved mode, byte-identical for identical inputs, public-safe by construction rather than by
review, and accompanied by an account of the run that made it — while the pinned schema stays the
single schema source and gains no field from this layer.

## Decision

### One production, the whole local chain, read-only, refusing by name

The producer (`holomind.spec.producer`, driven by the tracked console script) runs the chain the
earlier layers expose, in order, and refuses — by name, never with a degraded document — at every
step: each seed's own resolved contexts and the retrieval layer's own facet bundle plus its
expansion rounds; every consulted assertion id resolved again through the repositories (a consulted
id that no longer resolves is a refusal, not a skip); the direction's declared source families as
the only scope; the lens plan, its executions and its validations; one path, derived by default or
curated by explicit instruction, never both; the holistic synthesis over the already-narrowed
export, with the seed bundles' own grounded correspondences as the only bridges it may admit. The
run record beside the document carries each seed's resolved contexts and every derivation key the
chain produced — bundle keys, expansion keys, the lens plan key, each projection's key, the path
key, the synthesis key — so the account names the whole computation, not just its output. Nothing
in a production writes: the production issues reads through the repositories and the layers above
them, and a probe that watches every statement the run sends confirms no writing verb ever
appears.

### Public safety narrows first; nothing is read for its own sake and redacted after

The export rule is the graph snapshot projector's own rule, applied before anything downstream
reads: an assertion exports only when it is the live approved head of its lineage, its own
visibility admits public reading, its own export flag is set, and it carries at least one citation
whose manifestation resolves to public export under the same allowlists the pinned schema's
public-build fields state. Every exclusion is counted once — a consulted assertion omitted, a
citation omitted — and the document's own unresolved-questions block states the counts as counts,
naming no withheld id; the store's insert clock (`recorded_at`) never travels in the document, for
the same reason the snapshot projector drops it: it is a fact about when the canon was written to
the store, not about what the canon says, and carrying it would make the bytes depend on load
order. Sources export only with a byte-range locator, an allowlisted rights class and licence, and
an attribution whenever the licence demands one.

### The bytes are a function of the inputs, and the run record binds them

The derivation key folds the generator version, the schema version, the direction digest, the
declared context, the seeds, the resolved mode, the corpus revision digest, the registries digest,
the governed policy digest and every intermediate derivation key the chain produced; the produced
instant is folded from the corpus revision digest the same way, never from the clock. The run
record's own digest — computed over a payload that carries the document's digest, every count,
every key and the snapshot reference — is bound into the document's provenance as its run
reference, and `rebind` re-verifies each binding by name (run reference, derivation key, corpus
revision, produced instant, exported counts, document digest, snapshot reference, generated-choice
counts), so a document and a record that drifted apart can never pass for one production. A
tracked golden trio — expected document, expected run record, expected index row — is reproduced
byte-for-byte by a fresh run over a freshly loaded isolated schema, which is the determinism claim
made checkable rather than asserted; the specification index (a versioned fixture of index rows,
each row identity, digests and instants only, no content) is the registry of record for documents
this project produced and stands behind, and its loader refuses anything but well-formed rows of
the recognised format.

### Prohibitions are governed, generated choices are appended, never interleaved

The versioned prohibited-claims policy (one entry per direction, a version, a digest over the
version and every governed sentence, and a loader that refuses every malformed shape by name)
supplies the document's governed prohibitions verbatim and first; a production over a direction
the policy does not carry is refused ungoverned, never run on a borrowed entry. The synthesis's own
admitted bridges and refused bridges, and the differences between exported assertions that share a
node, generate preserve-invariants, prohibited-claim invariants and form-constraint entries that
are appended after the direction's declared invariants in one canonical order — so a reader can
always tell declared intent from derived material, and a retired determinant relation is visible
as the disappearance of exactly the material it grounded.

### Quality is measured, derived or honestly null; verification is the pinned validator plus this producer's own controls

The three quality axes never flatter: evidence coverage is MEASURED over the direction's declared
semantic-core claims against byte-ranged approved assertions; lens coherence is DERIVED only when
at least two lens projections ran, null with a basis naming the count otherwise; creative
readiness is HUMAN_RATED or null — no machine-rated number ever stands in for a reviewer's
judgement, and no numeric axis travels without the basis that measured it. A finished document is
verified by the pinned validator invoked exactly the way the contract tests invoke it, its
diagnostics carried verbatim, plus this producer's own negative controls: no refused parameter key
under any parameters object and nothing in the execution intent beyond the two opaque hint
references; every source itself public-exportable; every exported assertion's evidence non-empty
and resolving into the document's own sources; one producer of record; a real derivation key,
never a placeholder. A refusal never yields a document.

### The document is an artifact, not a canonical record

Nothing a production reads or writes touches the canonical tables' authority: the specification
document itself is never persisted as canon, and the run record lands as a regenerable file beside
the document under the tracked index. The store's own specification record table and job queue
stay unwritten by this producer — a dequeuer that promotes specifications to durable runs is a
separate decision, and until it exists a derived document that nobody stands behind must not
accumulate as if it were one.

## What this decision does not do

It does not add a field to any pinned schema, re-implement a validator, or re-decide anything an
earlier layer owns — approval and supersession belong to the distiller and the repositories, mode
resolution to the epistemic layer, lens admission to the mathesis registries and runtime, bridge
grounding to the synthesis, public exportability to the same rule the snapshot projector applies.
It does not rate readiness, estimate coverage, or invent a prohibition the governed policy does
not carry. It does not persist the document as authority, enqueue itself for later runs, or emit
anything beyond the document, its run record and its index row. And it does not carry an execution
value of any kind: the document names what a consumer may build from it and where the run's
evidence lives, never how to execute it.

## Consequences

A specification can be produced from nothing but the canonical tables, one direction record, the
versioned fixtures the run reads and the caller's own run parameters, and re-produced identically;
a private fact never has to be trusted not to leak because the narrowing happens before anything
else reads; a consumer can re-verify the document against its run record binding by binding
without access to the working database at all; and the golden trio plus the mutation probes — each
of which replaces one line of the producer's own source and shows the property that goes red —
keep the producer's rules from silently becoming folklore.
