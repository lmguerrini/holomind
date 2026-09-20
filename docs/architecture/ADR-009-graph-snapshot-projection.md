# ADR-009: Static graph snapshot projection and its public-safety filter

## Context

Every prior layer reads the canon under a resolved epistemic mode and reports what it excluded and
why; none of them decides what is safe to publish. A representative view of the canon — sources,
contexts, refractions, admitted bridges, curated and derived paths, a node's own precomputed
neighbourhood — has to leave the canonical PostgreSQL store as one static, verifiable document before
any renderer ever touches it: a private-only citation or a private-only assertion must never reach that
document, whatever the reading mode admits it as evidence, and the document has to be byte-identical
for byte-identical inputs so a later render is provably the same graph twice. The pinned graph snapshot
schema is closed at every level (`additionalProperties: false` throughout), so nothing new is added to
the contract; every representative element has to be carried by a field the schema already declares.

## Decision

### Public safety is a producer-side filter, never a redaction

An assertion is exportable only when it is itself the live head of its own lineage (already guaranteed
by the canonical queries the retrieval layer reads through), its own `visibility` admits public reading,
its own export flag is set, and it carries at least one citation whose manifestation resolves to public
export (see the two routes below), shaped the way the pinned schema's own allowlists require — a rights
class and a licence id the public build admits, and, when the licence itself demands one, a non-empty
attribution. Every other citation of an otherwise-exportable assertion is left out and counted once; an
assertion with no exportable citation left is left out and counted once itself, whether or not its own
flag said it could be published. A relation, a node's epistemic reading, a lens's drawn material and a
path's own evidence are all built only from this already-filtered pool: nothing is ever read for its own
sake and then redacted afterward. On a canon where nothing at all is exportable, the projector still
returns a schema-valid, verifier-accepted document — the requested seeds as bare nodes, zero relations,
the omission counts, and a text equivalent that says so plainly — never an empty file and never a raised
error.

### A citation's export permission is read live, never trusted from what it was recorded against

The admission registry is append-only: a manifestation's export permission can change, later, only
through a superseding admission record naming the same bytes. A citation keeps naming the manifestation
id it was recorded against, which may by then be a retired record — so its own `public_export_allowed`
mirror is never trusted at projection time. Instead, the projector reads the live head of that
manifestation's own supersession chain (repeatedly the row whose own `supersedes` names the current id,
until none does, in either the CDM `digital_manifestation` table or the registry's own
`manifestation_record`); the head must carry the same `sha256` as the originally cited record — a
different witness under a later id in the same chain is never the same evidence, and a mismatch is
refused and counted exactly as an unexportable citation is — and its own flag, rights class and licence
id decide the rest. The exported `source_reference` names the head's own id, never the one the citation
happened to record.

A manifestation the ordinary chain itself never marks exportable can still export through a second,
independent route: a project-authorised entry of the tracked, public-safe registry
(`fixtures/registry/public_export_authorisations.json`, loaded by `load_public_export_authorisations`)
naming this exact manifestation id and the same `sha256` the store actually holds under it. Either route
alone is sufficient, and both are still held to the same public-build allowlists; the exported
`source_reference` for an authorised citation names the entry's own id and rights fields, since no
supersession renamed anything. The loader refuses, by name, before returning anything: a malformed
entry, a duplicate manifestation id, a rights class or licence id outside the pinned schema's own
public-build allowlists, an empty authorisation basis, and a path-shaped value in any field — this
repository's own copy of the file carries the synthetic entries the golden canon needs, named
`authorised_by: "synthetic golden canon"`, alongside the project's own real, governance-recorded
authorisations of actual material; neither set is invented here.

### The exported graph is a closure under one resolved mode

The mode is resolved exactly once, at the very start of a run (an unknown override is refused by name,
never silently substituted), and every downstream computation — the facet walk, the lens plan, every
curated or derived path — runs under that one value. For each requested seed, one local hop
(`compute_facet_bundle`) and a declared number of further progressive rounds (`expand_bundle`, called
once per node the previous round newly reached, in sorted order) build the closure the seed's own
representative neighbourhood is drawn from. That walk bounds the pool of assertions the document can
be built from and names its own truncations, but never the layers a viewer sees: each
`presentation.visible_clusters` entry `expansion:<seed>:<k>` holds the nodes at exported distance `k`
from the seed — a breadth-first walk over the exported relations alone, an n-ary assertion joining every
endpoint it exported at one step, run for the same number of layers — so a viewer can walk the same
neighbourhood one precomputed step at a time from the file alone, with a truncated round named as such,
and a withheld assertion can never shorten the distance the document states. A node the exported
relations never join to the seed is in no layer; the withheld evidence behind it is already counted.
A relation is emitted only when both its endpoints survive into the exported node set; an edge that
would otherwise dangle is dropped and counted into the accessible text's own tally, never emitted with an
endpoint the document does not carry. A declared node or relation budget only ever trims the
*discretionary* extension beyond the seeds themselves, a resolved bridge's own reached context, and the
nodes an accepted path actually walks — all three stay in the document however small the budget, and the
budget's own bite is always named.

### Contexts, refractions and bridges ride the fields the schema already has

A node's contexts become `context:family:*`, `context:source:*`, `context:work:*` and
`context:tradition:*` clusters, built only from what the document itself already carries — the
registry-shaped family of the id, and the sources, works and traditions the *exported* assertions and
citations naming the node actually attest (never `retrieval.contexts.resolve_contexts`, which reads every
admitted assertion, private ones included); its epistemic status and axes are
derived only from the exportable, admitted assertions that actually name it, and read `UNKNOWN`
throughout when none does — the third answer, never a default. Every registered lens gets one
`lens_states` entry, active or not, so a viewer never has to infer a lens's absence from silence; an
active lens's own operator results become derived nodes (kind `figure`, `ratio` or `state` depending on
the lens), carrying no citation and no epistemic claim beyond `synthetic_or_design_hypothesis`, joined to
their own operator by one `encodes` relation. A grounded cross-domain bridge is exported as an ordinary
relation carrying the bridge assertion's own claim type and grounding — never recast as a stronger claim
than the bridge itself makes — plus a `bridge:*` cluster naming the reached context, its grounding mode
and its noetic facet. A curated path (`build_path`) and a derived one (`derive_path`) are both narrated
with a `CURATED —`/`DERIVED —` prefix naming their own limits, and a path whose own evidence turns out not
to be exportable, or whose derivation the retrieval layer itself refused, is left out of `paths[]` and
named in the accessible text instead of silently vanishing.

### Determinism and content binding

Node positions are a pure function of the sorted node ids and the caller's own layout seed, folded
through a fixed hash rather than Python's own randomised `hash()`, so two runs agree in any process under
any hash seed; a collision is refused outright rather than silently rendered on top of itself. Every
collection this projector assembles from a dictionary or a set along the way is sorted again, by id, at
the point it becomes part of the document, so an upstream iteration order — however it was reached — is
never a fact the output depends on. `created_at` is folded from the corpus revision digest, never read
from the clock; an assertion's own store-side insertion timestamp is never exported at all, for the same
reason — it is a fact about when a row was written, never about what the canon says. The document's own
`digest` is a sha256 over its canonical JSON with the digest field itself removed, using the exact
canonicalisation (sorted keys, compact separators, an integral float folded to a plain integer) the
pinned verifier's own recomputation uses, so a consumer that recomputes it independently always agrees.

### Verification is a hand-off, never a re-implementation

`verify_snapshot` runs the pinned checkout's own verifier as a subprocess, exactly as the contract test
suite already does, and adds a second, independent pass over the produced document alone: every source
reference is checked again for its own public-export shape, every nested producer-shaped field is
checked again against the declared one, and every id a relation, a path, a lens state or a visible
cluster names is checked again for actually resolving among the document's own nodes, relations and
lenses. Given a store, a third, store-backed pass re-resolves every named `manifestation_id` fresh
against the live supersession chain and the tracked authorisations, so a flag the document merely
asserts is never taken on trust. No pass trusts another; the combined verdict accepts only when every
pass that ran does.

### The viewer is a true derivative, never a second source of truth

`ui/graph-explorer` is a separately buildable consumer of the document above, never a second projector:
an `Engine` derives one renderer-neutral scene model from a validated document's `semantic`,
`presentation`, `lens_states` and `paths`, and every renderer -- the Canvas2D renderer, the WebGL2
renderer, and the pure-JS reference rasteriser the acceptance suite and the bundle's own stills run
against under Node -- draws that one scene through the same shared projection and hit-testing math, over
the same node identities. The engine never lays the graph out a second time: every position it reports
came from `presentation.node_positions` already, and a document whose `layout_seed` changes while its
recorded positions do not leaves every position the engine derives untouched. No epistemic field -- claim type,
grounding mode, rights class, an epistemic axis -- ever reaches the scene a renderer reads; only ids,
labels, kinds, positions, cluster and lens membership, and emphasis in `[0, 1]` do, so a renderer can
never key a visual choice on an evidentiary judgement the document itself never asked it to see.

A `StaticGraphDataSource` is the viewer's only way to reach a document -- an object handed in directly, a
file read once, or a same-origin fetch of a static file -- and it revalidates the shape the engine
depends on before deriving anything from it: a source reference not marked for public export, or a
document whose own producer and run-reference fields contradict each other, is refused by name before
the engine ever sees it, exactly as the private-leak and mixed-producer negative fixtures beside the
golden document exercise. Nothing here re-runs the contract verifier or recomputes the document's own
digest; it is the last, cheap refusal a static consumer owes itself, never a replacement for the
producer-side and contract-level checks above.

The representative dataset's own promises are kept by the same one scene: a node's precomputed expansion
layers (`expansion:<seed>:<k>`) are walked one step at a time from the file alone, never from a live
query; a node id outside `semantic.nodes` -- however it was reached, a stale link, a search, a truncated
layer -- shows the explicit "not in this dataset" notice rather than an invented node or a silent no-op;
a path's own `CURATED —`/`DERIVED —` narration prefix is the only source of its replay label; and a
relation's family, claim type and grounding mode read identically under every camera preset, because the
camera only ever changes the view the one derived scene is seen through. A bundle built from this
snapshot records its own sixteen-check acceptance result (each check's outcome kept as data, never
folded into a pass by a thrown exception), a tracked SVG still of the same scene in 2D and in 3D --
rendered as text, not pixels, so every tracked byte stays as scannable as any other tracked file, while
the reference rasteriser's own pixel buffer stays the acceptance suite's -- and a text equivalent naming
what each still shows -- built by this bundle, from its own render, over this one document, every time.

## What this decision does not do

It does not add a field to the pinned schema, recompute anything the contract's own verifier already
computes, consume the persistence layer's projection outbox (this is a full rebuild from the canonical
tables every time, never an incremental one), or repoint any operational pointer. It does not decide
what a renderer does with the document once it has one — that is a separately buildable consumer's own
concern. It does not widen what counts as an approved, mode-admitted relation, a grounded bridge or a
registered lens: every one of those questions is answered exactly the way the retrieval, epistemic and
mathesis layers already answer it, never a heuristic of this layer's own.

## Consequences

A representative snapshot can be produced and independently re-verified from nothing but the canonical
tables and the caller's own run parameters; a private fact never has to be trusted not to leak because it
is never read into the export path in the first place, and a viewer or a later audit can recompute the
document's own digest and mode resolution without access to the working database at all.
