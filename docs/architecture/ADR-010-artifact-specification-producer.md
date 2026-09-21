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
curated by explicit instruction, never both — and a derived walk never outruns the evidence the run
actually consulted, because its search is bounded by the facet walks' own reach, no wider than the
nodes they visited and no deeper than the farthest of those nodes lies from the first seed over the
relations the walks admitted, so a path that rests on a relation this run cannot carry refuses with
the reason that actually kept each relation out — never consulted, out of family, or approved but
withheld; the holistic synthesis over the already-narrowed
export, with the seed bundles' own grounded correspondences as the only bridges it may admit, and a
mode that leaves the synthesis nothing it can compose per assertion — every reading filed under a
facet the contributing rows themselves do not carry — refuses as this producer's own refusal, by
the mode's name, never as the synthesis layer's validation error on the producer's behalf. The
derived walk is likewise derived inside the evidence the run may carry — every relation it may
choose is one of the consulted assertions that survived both the scope and the export narrowing —
so it takes the in-family walk when the lowest-id relation out of the seed lies outside the
declared families, the carried-relation refusal just named stays for a curated walk alone, and a
walk that cannot be derived inside that set refuses by name. The
run record beside the document carries each seed's resolved contexts and every derivation key the
chain produced — bundle keys, expansion keys, the lens plan key, each projection's key, the path
key, the synthesis key — so the account names the whole computation, not just its output; its
account of the synthesis's bridges is threefold and never collapsed, because what the bundles
offered and what the synthesis admitted are two facts: `bridges_offered` names the grounded
correspondences the seed bundles handed the synthesis, `bridges_admitted` names the synthesis's
own bridges — exactly the ones the generated prohibitions hang from — and `bridges_not_admitted`
names each offered bridge that admission passed over, with the synthesis's own recorded limit for
it when it carries one and with the statement that it recorded none otherwise, a skipped
correspondence being a fact of the run to report rather than a silence. Beside those keys and
accounts, `facet_refusals` names each seed's own refusals — the seed's bundle refusal reasons in
bundle order, then each expansion hop's own named exclusions and truncations prefixed with the hop
they belong to — every string carried verbatim from the retrieval layer rather than rephrased,
filtered or reordered, an empty account carried as an empty one, and the whole mapping bound by the
record digest like every other field of the record's account. Beside the registries and policy
digests, the derivation key and the record both carry an `authorisations_digest` over the
public-export authorisation entries the run consulted — each entry's manifestation id, byte
identity, rights class, licence and rights statement, sorted by manifestation id and nothing else —
so a production under one authorisation state is never reproducible under another, an empty
registry included. Nothing
in a production writes: the production issues reads through the repositories and the layers above
them, and a probe that watches every statement the run sends confirms no writing verb ever
appears.

### A declared source family is one of exactly two kinds

A direction's declared source families — the ratified sources the direction stands on — resolve
through exactly two kinds: a registry primitive set, the numeric anchors, resolved to the
registered primitives the set carries, or a governed Work family, a canonical `work` row's own
identity without its prefix, resolved read-only against the store to that row's single `work.`
participant and admitted when an assertion carries exactly that participant. Nothing else is a
family: a scope record that names one a registry set does not carry and no canonical work row backs
is refused by name, with both kinds named, because a scope record may never name a family no
evidence can ever belong to. The Work kind is what lets a direction rest on the treatises it
actually cites — the two treatises of Boethius, De institutione arithmetica and De institutione
musica, beside De luce and the Timaeus, each one reachable through an assertion whose only family
link is the work it names — rather than on registered primitives alone, while the accounting stays
exactly as it was: an assertion touching no declared family of either kind is counted out of scope
once and never exported, and the declared families travel inside the direction digest, so adding
one moves the derivation key.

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
order. The scope's own exclusions are stated in the same block in the same idiom — one sentence
naming how many consulted assertions are out of scope because they touch no declared source
family, and that no statement of the specification is drawn from them — so the public account of
the accounting is complete: omitted, withheld and out of scope each stand as their own count.
Sources export only with a byte-range locator, an allowlisted rights class and licence, and
an attribution whenever the licence demands one. A citation's own mirrored rights statement and
rights evidence never travel into the document: a rights text is a fact of the live head, which may
have superseded what the citation mirrored when it was recorded, so this producer omits both
exactly the way the graph snapshot projector's own public projection omits them — the head's own
rights statement still travels as the attribution whenever the licence itself demands one.

### The bytes are a function of the inputs, and the run record binds them

The derivation key folds the generator version, the schema version, the direction digest, the
declared context, the seeds, the resolved mode, the corpus revision digest, the registries digest,
the governed policy digest, every intermediate derivation key the chain produced, the layout seed
and the whole production budgets — which carry whether a graph snapshot was produced at all, so
two layouts, two budgets or a run without its snapshot can never share one key; the produced
instant is folded from the corpus revision digest the same way, never from the clock. The run
record's own digest — computed over a payload that carries the document's digest, every count,
every key and the snapshot reference — is bound into the document's provenance as its run
reference, and `rebind` re-verifies the record's own digest first, recomputed over the record's
whole payload by the one shared function the writer itself uses, so any field of the record's own
account edited after the fact — a chain key, the mode, the seeds, a count, the snapshot reference,
any field at all — refuses before any document-side binding is even read; then each binding by
name (run reference, derivation key, corpus
revision, produced instant, exported counts, document digest, snapshot reference, generated-choice
counts), so a document and a record that drifted apart, or a record edited and honestly re-digested
into a record the document was never bound to, can never pass for one production. A
tracked golden trio — expected document, expected run record, expected index row — is reproduced
byte-for-byte by a fresh run over a freshly loaded isolated schema and by fresh interpreters under
differing hash seeds, which is the determinism claim
made checkable rather than asserted; the specification index (a versioned fixture of index rows,
each row identity, digests and instants only, no content) is the registry of record for documents
this project produced and stands behind, and its loader refuses anything but well-formed rows of
the recognised format. A row produced over the tracked synthetic golden canon carries that canon's
own marker — a marker no production over the project corpus may claim — so the synthetic canon's
document and a real production of the same direction and version sit in the index beside each
other without either impersonating the other; the tracked console script writes a production's
three artifacts under its output directory and registers the index row, refusing a derivation the
index already carries.

### Prohibitions are governed, generated choices are appended, never interleaved

The versioned prohibited-claims policy (one entry per direction, a version, a digest over the
version and every governed sentence, and a loader that refuses every malformed shape by name)
supplies the document's governed prohibitions verbatim and first; a production over a direction
the policy does not carry is refused ungoverned, never run on a borrowed entry. The synthesis's own
admitted bridges and refused bridges, and the differences between exported assertions that share a
node, generate preserve-invariants, prohibited-claim invariants and form-constraint entries that
are appended after the direction's declared invariants in one canonical order — and a generated
prohibited claim names its correspondence by the two participants the bridge connects, never by
the store identifier that recorded it, so a consumer of the public document reads the terms of the
correspondence without dereferencing anything — so a reader can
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
