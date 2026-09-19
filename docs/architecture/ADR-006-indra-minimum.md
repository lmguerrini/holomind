# ADR-006: Indra meta-topology minimum — NodeFacetBundle and HolographicPath

## Context

ADR-004 gave HoloMind a mathesis registry and ADR-005 a lens runtime that projects the same canonical
state through a registered interpretive policy, never writing canon and never inventing a bridge between
traditions. Indra is the layer above both: the mandate's `every_node_is_portal` names a possibility, not a
universal guarantee — a canonical node may expose its local relations and, where an approved bridge
actually grounds one, a reading of another tradition's own material, but the absence of such a bridge is
never papered over with a similarity edge or a silently truncated neighbourhood. R68 requires a
`NodeFacetBundle` computed within a declared budget, without invented edges; R70 requires a
`HolographicPath` that serialises with its citations and evidence nodes preserved; R71 forbids implying
universal connectivity. This capability is the P0 minimum over PostgreSQL at pre-application snapshot
scale — no Neo4j, no live API, no recursive community expansion.

## Decision

Two pure, read-only computations over the canonical `assertion` table, both narrowed by the CAP-014
epistemic mode before anything is built from what they read, and a bridge-grounding rule shared by both
the lens runtime and Indra so the two layers can never drift into two different definitions of "grounded".

### The shared grounding rule

`epistemic.bridges.grounds_correspondence(assertion, traditions)` and
`epistemic.bridges.traditions_of(entity_ids)` are the same predicate and the same registry-id-shape
reading `mathesis.lens_runtime` used privately before this capability — moved to the bridge layer under
public names and imported back into the lens runtime, so an approved, academically grounded
`corresponds_to` assertion reaching every named tradition, unrefused by the module's own
cross-tradition-identity check, is the one and only thing either layer ever accepts as a bridge. A
tradition comes from a registry-shaped entity id's own third segment
(`hm.primitive.pythagorean.ratios.fifth` → `pythagorean`); an id this shape does not resolve names no
tradition and is never guessed at.

### Facet bundle

`retrieval.facets.compute_facet_bundle(database, node_id, *, mode, budget)` walks the approved assertions
naming `node_id` (a parameterised jsonb-containment read, never a query string built from the id), then
their other participants' approved assertions, breadth-first, up to `budget.hops`. Rows discovered at each
hop are read and walked in one canonical order — sorted by id — regardless of how the discovery query or a
plain `set`'s own iteration happened to return them, so a mode-exclusion reason is appended in that same
order every time: two computations over one canon are byte-identical whatever process or hash seed
produced them, never merely two computations inside one process. Each round's own findings are narrowed
by `epistemic.modes.view` before any of them is added to the pool or expands the next round's frontier, so
a row a mode excludes (`SOURCE_LITERAL`'s reading-layer boundary, most concretely) never contributes its
other participants to a later hop, and is named in `refusal_reasons` as a mode exclusion rather than
silently missing. Each round's frontier is exactly the mode-admitted nodes the previous round discovered,
so a round that would have kept expanding past the budget is reported, never silently dropped. Local
context is one `LocalRelation` per admitted assertion and non-triggering participant, sorted by hop then
assertion id then the other node, capped at `budget.max_relations` with a named budget reason when the cap
bites. Cross-domain facets are one `CrossDomainFacet` per other tradition the admitted pool actually
reaches, grounded by the lowest-id admitted assertion that `grounds_correspondence` accepts for that pair
of traditions; a reachable tradition with no such assertion gets a named refusal ("no approved
academically grounded Correspondence bridge (B6)") and no facet, and a node whose own id resolves to no
tradition is refused the same way while its local relations are still reported on their own terms. Every
cap — hops, relations, facets — is a `refusal_reasons` entry naming the field, the limit and how much was
omitted; nothing here is ever truncated without saying so. `corpus_revision_digest` is a sha256 over the
canonical JSON of every row actually consulted, admitted or not — ids, statements, predicates,
participants, axes, status, grounding mode, claim type, reading layer, noetic facet, visibility, and every
citation's own locator fields, the same field set `mathesis.lens_runtime` digests a corpus revision
through, so the two layers can never disagree about what changed — split into the admitted pool and every
row a mode excluded along the way (each tagged as excluded), since those excluded rows are exactly what
`refusal_reasons` already names: a bundle whose named exclusions differ from another's can never share
that other bundle's digest. `derivation_key` folds the node id, mode, budget and that digest together with
a fixed computation version, so two runs over the same canon are byte-identical and a changed relation, a
changed bridge-grounding field (a bridge's own `grounding_mode`, most concretely), a changed citation byte
range, or a changed mode-excluded row is never silently absorbed into an unchanged key.
`attach_lens_projections` is the only way a lens's own
reading joins a bundle, keyed by lens id in an immutable mapping — a `MappingProxyType` a bundle validates
into on construction and that `attach_lens_projections` rebuilds through the same validation on every
attachment, so neither a freshly computed bundle nor an already-attached one can ever be mutated in place;
two projections sharing a lens id, or a lens id already attached, are refused by name rather than ever
folded into one facet — the same `keep_facets_separate_unless_explicit_correspondence` policy ADR-005
already applies to two lenses over one seed.

### Path

`retrieval.paths.build_path(database, ordered_node_ids, *, mode, title)` checks every consecutive pair
through the assertions naming both nodes (again one parameterised jsonb-containment read per pair), takes
the mode-admitted subset, and picks the lowest assertion id when more than one remains — the same
deterministic-choice rule, applied to a two-node join instead of a bridge. A pair with no admitted
assertion at all is refused by name (`PathRefused`, carrying the pair and the status of whatever row, if
any, joined it but was not admitted) rather than ever bridged by a passage-similarity neighbour or an
unapproved row; a pair joined by both an admitted relation and other, non-admitted rows keeps the chosen
relation and records every excluded row as a named `refused_expansion` naming its own status, so a
narrower mode or a lower-status row is never a silent gap. A joining row whose own stored status is
`approved` but that the mode itself kept out is never named by that bare status word alone — the mode's own
message would be lost, and "approved" on its own reads as though the row should have become the relation
— so both `PathRefused` and `refused_expansion` carry the mode's own reason for that row instead. Citations
are the chosen relations' own evidence, in path order; evidence nodes are their manifestation ids,
deduplicated and sorted. `corpus_revision_digest` covers both the chosen relations and every refused
expansion — each by its own content and the status it carried, the same admitted/excluded split a facet
bundle's digest makes — so a path whose only difference from another is a candidate, superseded or
mode-excluded row joining one of its pairs can never share that other path's digest or key; `derivation_key`
is content-bound the same way a facet bundle's is.

### Contract projection

`to_holographic_path_reference` projects a `Path` into the pinned `holographic_path_reference_v1` shape:
`path_id`, `title`, `ordered_node_ids`, and `citations_ref` — a content-bound reference over the path's own
citations, since the installed schema types this field as one string, never an array of ids.
`snapshot_ref` is omitted outright; no `GraphSnapshot` exists before CAP-019 produces one, and this
projection never invents a reference to something that does not exist yet.

## What a bundle or a path is, and is not

Both `FacetBundle` and `Path` are derived and regenerable, computed fresh from a read-only pass over the
canonical tables; neither is a `CanonicalRecord`, and no repository accepts either — a real attempted
insert fails before any SQL is sent, the same structural guarantee ADR-005 already holds for a
`LensProjection`. Neither function ever queries `passage_index`: a passage-similarity neighbour, however
close, is retrieval (CAP-008), never a graph relation and never a facet. Neither ever rewrites an
assertion's own axes, participants, or status. A grounded bridge or an admitted relation is exactly what
the canonical state already carries; nothing here invents one.

## Consequences

A later snapshot projector (CAP-019) or ArtifactSpecification producer (CAP-020) can consume a
`FacetBundle`'s or a `Path`'s projection to the untouched domain shells (`NodeFacetBundle`,
`HolographicPath`) without ever re-deriving the grounding rule or the budget policy themselves. Because
the grounding rule now lives in one place, a future third consumer of "is this a real bridge" inherits the
same answer the lens runtime and Indra already share.

## Deliberately not decided

This decision does not add recursive community expansion beyond a declared hop budget, a Neo4j-backed
graph engine, a live API, a visual layout, or `GraphSnapshot` production — CAP-019's own concern once a
snapshot format is ratified. It does not decide what a presentation layer does with two disjoint bundles
of the same node, nor does it add a third relation-discovery mechanism beyond the canonical
`assertion` table and the shared Correspondence rule.

## Amendment: mode-gated grounding, canonical contexts, and a bounded recursive minimum

### Context

The original decision required `grounding_mode == "academic"` on every bridge, so a valid noetic or
symbolic correspondence — approved, evidence-backed, stated on its own terms — could never ground a
cross-domain facet at all, whatever mode read it. It also read a tradition from a canonical node's own
registry-shaped id alone, so a Concept, Symbol or other non-registry node could carry local relations but
never a context of its own; and the facet bundle, once computed, was a single fixed snapshot with no way
to walk one hop further, nor a way to derive a `HolographicPath` from a seed rather than a caller-supplied
list.

### Decision

`epistemic.bridges.grounds_correspondence` drops the academic-only clause and instead takes the ids the
caller's mode already admitted as evidence (`admitted_ids`, keyword-only and required): grounding is
approved status, mode admission, the `corresponds_to` relation family, none of B1/B2/B4/B5, B6 only for an
identity-like operator, and full reach over the named traditions — never a universal grounding-mode
requirement. A mode that still wants only historically grounded bridges (ACADEMIC_HISTORICAL) states that
requirement in its own view before an assertion ever reaches `admitted_ids`, the same way it already
withholds every other kind of evidence it does not admit. B3 (`visibility_boundary`) is applied where it
always had to be checked pairwise — between the bridge and each assertion it licenses — by the caller,
`retrieval.facets`, not by the predicate itself.

`retrieval.contexts.resolve_contexts` is a new, small computation beside the bridge gate: a node's
registry-shaped family (as before), the sources its own admitted assertions cite (through the
manifestation each citation names), and the canonical `Work`/`Tradition` records it relates to or is one
of — every class empty is named, never silently absent, and an id shaped like a canonical reference that
resolves no live row is reported unregistered rather than counted. This is how a Concept, Symbol or Work
node becomes a portal without a registry id: through what it is actually related to, never through an
invented edge. `retrieval.facets.compute_facet_bundle` reads this same resolution for the node itself and
builds its cross-domain facets against it: an admitted bridge whose participants reach a family, a cited
source, or a canonical work or tradition the node does not already carry grounds one `CrossDomainFacet`
per such context, labelled with the kind `resolve_contexts` would itself report it under — a node whose
own id carries no registry prefix is never refused outright the way the original decision above still
describes; only a registry-shaped id no live approved assertion names at all still is.

`retrieval.facets.expand_bundle` adds one incremental hop to an already-computed bundle at a time, from a
node the bundle already reached: admitted relations, newly reached nodes, mode exclusions and a named
cycle where a relation loops back to an already-visited node, every budget cap named exactly the way the
original computation already named its own. `retrieval.paths.derive_path` is the seed-based counterpart
of `build_path`: a single breadth-first walk over approved, mode-admitted relations, bounded by hops and
visited-node caps, producing a `Path` whose `provenance_kind` is `DERIVED` rather than `CURATED` — the
distinction lives in HoloMind's own derived record and is exposed to a later run record through
`to_path_provenance`, never in the pinned `holographic_path_reference_v1` shape, which gains no field.

### Consequences

A noetic or symbolic correspondence now carries exactly the same standing as an academic one, once a
mode has actually admitted it as evidence: the meta-topology can traverse a `mystical_perennial` or
`symbolic_analogical` bridge as such, with its own grounding, facet, axes and interpretation boundary
attached, never presented as a historical claim. An arbitrary canonical node kind can be a portal on the
strength of what it is actually related to, and a bundle can grow one attested hop at a time instead of
being fixed at the moment it was first computed. None of this widens what counts as a relation: every
edge `expand_bundle` or `derive_path` walks is an approved assertion a mode has admitted, exactly as
`compute_facet_bundle` and `build_path` already required.

## Facets are the other endpoint's own context, reached through an admitted bridge

### Context

The gate's "at least two named traditions" reads a tradition from a registry-shaped id alone
(`epistemic.bridges.traditions_of`); a `Work`- or `Tradition`-shaped participant, carrying no registry
prefix, never counted toward that span. A bridge whose only two participants were both such ids -- an
ordinary cross-work correspondence, the most concrete case -- therefore spanned zero traditions and could
never ground, whatever the two works otherwise attested; and a bridge already reaching one of the node's
own already-attested contexts (a co-participant `resolve_contexts` had already counted as the node's own
work, tradition or source) never exposed that context as a facet again, since it was never "beyond" the
node's own reading in the first place -- even when the *other* endpoint's own further attestation (a
source only that endpoint's own assertions cite, most concretely) was never itself the node's own.

This is also the gate's own reach limit, stated plainly here rather than left implicit: the gate's span
requirement is over identity contexts a bridge's own participants actually carry, never invented or
inferred from similarity -- and two *distinct* identity contexts are required, where a registry-shaped id
names its own family and any other id names only itself. A Concept- or Work-shaped bridge naming exactly
one registry family and nothing else therefore does span two such contexts (the family, and the Concept's
or Work's own id), and grounds a `family` facet on the Concept or Work side; nothing grounds on the
registry side of that same bridge unless the registry participant's own endpoint carries a context beyond
that one bridge. What still grounds nothing is a bridge whose participants all share one identity context --
two registry-shaped ids of the same family, most concretely -- a single named context is never a
cross-domain merge, whatever mode admits the row. A `tradition`/`work`/`source`-kind facet only ever
arises through a bridge whose own participants already span two such contexts on their own terms.

### Decision

`epistemic.bridges.grounds_correspondence` gains one keyword-only parameter, `contexts_of`, defaulting to
`traditions_of` unchanged (registry-shaped ids only, so `mathesis.lens_runtime` and every prior caller keep
the exact reading they already had): a caller may inject a wider resolver, and the gate consults exactly
that one, never a fixed reading of its own.

`retrieval.contexts.identity_contexts_of` (built on the same `_families_of` a node's own registry family
already resolves through) is that wider resolver: a registry-shaped id names its own family or families,
complemented by the mathesis registries exactly as `resolve_contexts` already reads them; every other id --
`work.*`, `tradition.*`, `concept.*`, or any other shape -- names only itself. `retrieval.facets` passes
this resolver to the gate, so a bridge whose two participants are, say, two `Work`-shaped ids now spans two
identity contexts (each work names itself) and grounds exactly as a two-family bridge already did, once a
mode has admitted it -- never through a similarity edge, never through an invented tradition.

A grounded bridge's facets are always the *other* endpoint's own context, never the node's: a
registry-shaped other participant contributes its own family (unless it is the node's own family already,
still excluded); a `work.*`/`tradition.*` other participant contributes itself, but only as a facet when a
canonical row actually backs it -- an unregistered one is named in `refusal_reasons`, never invented as a
facet -- and its own admitted assertions' sources still stand as source facets regardless; a source facet
is the set of sources cited by that other participant's own admitted assertions, other than the bridge
itself and every other joint assertion that also names the node -- only the bridge's and every joint
assertion's own citations are excluded, never a source by its id alone, so a source the other participant
cites on its own still stands as a facet even when the node's own assertions cite that very source too.
The prior subtraction against the node's own already-attested work/tradition/source contexts is dropped
for these two kinds -- only a registry family still excludes the node's own -- since a bridge naming a
context the node also happens to carry through a different, non-Correspondence relation is still a real
cross-domain bridge on its own terms.

`retrieval.facets._COMPUTATION_VERSION` moves to `facet-bundle-v3` for this reading; every stored
`derivation_key`/`corpus_revision_digest` from the prior rule is stale and must be recomputed, never
compared against a `v2` key as though the two rules agreed.

### Consequences

A `Work`-to-`Work` (or `Work`-to-registry-family) Correspondence now grounds a cross-domain facet under a
mode that admits it, exactly as a two-tradition registry bridge already did -- an ordinary cross-work
correspondence is no longer invisible to the meta-topology merely for naming no registry id. The gate's own
reach limit is unchanged in kind, only widened in what counts as a context: two *distinct* contexts must
still be named and reached, so a Concept- or Work-shaped bridge naming exactly one registry family grounds
a `family` facet on the Concept or Work side (the family and the Concept's or Work's own id are two
distinct contexts), but nothing on the registry side unless that endpoint carries a context of its own
beyond the one bridge. What still grounds nothing is a bridge whose participants all share one identity
context -- two registry-shaped ids of the same family, most concretely -- and a `tradition`/`work`/`source`
facet still only ever arises through a bridge whose own participants already span two such contexts --
never invented, never chosen arbitrarily.
