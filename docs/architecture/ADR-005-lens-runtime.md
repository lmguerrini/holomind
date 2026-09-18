# ADR-005: Lens runtime — PythagoreanHarmonyLens and LullianCombinatoryLens

## Context

ADR-004 gave HoloMind a registry of primitives, operators, topologies, lenses and metrics, and a small
library of checkable topology structures, but declared no execution: a `LensRecord` names the sets a
lens draws on and carries no plan. The mandate is explicit that exposing a lens's reading of the
canonical state must never rewrite assertion authority: a lens ranks, groups and lays out the same
approved assertions differently for different interpretive traditions, but it does not write canon, does
not elevate `historical_evidence` or any other epistemic axis, and never invents a bridge between two
traditions that the canonical state itself does not carry.

## Decision

`holomind.mathesis.lens_runtime` adds three pure, database-free classes and a small set of records over
the same canonical state the mathesis registries already declare.

`LensPlanner.plan(seed, registries, mode, *, user_override=None)` reads a seed — a mixed sequence of
admitted `Assertion` rows and bare concept ids — and activates every registered lens whose primitive or
operator sets the seed touches: a participant entity id or concept id equal to a real primitive or
operator registry id, or equal to a set slug named directly. Matching is deliberately never done on the
*value* of a normalized relation family alone (`predicate.relation_family` is still one of the touched
values, it simply never resolves to a registry id or a set slug): two lenses can share a relation family
in their own vocabulary (`harmonize` and `concordantia` both normalize to `harmonizes_with`), and
activating a lens purely because a shared family appears would be the invented, cross-tradition bridge
the conflict policy exists to refuse. An explicit `user_override` names a lens id to force on (with a
reason recorded verbatim) or `"-" + lens_id` to suppress it, whatever the seed touches. The result is a
`LensExecutionPlan` — a runtime model distinct from the computation-free domain shell of the same name,
which stays untouched — carrying one `LensActivation` per active lens and a `derivation_key`: a sha256
over the canonical JSON of the seed's ids, the active lenses' ids and versions, a digest of the whole
registry state, the mode, and the override.

`ExecutionEngine.execute(plan, assertions, registries)` first narrows `assertions` to the mode's own
admitted evidence (the epistemic layer's `view`, approved rows only) and then, for each active lens, calls that lens's
`project` function over the admitted pool. A lens draws only on an assertion every one of whose
participants belongs to its own primitive or operator sets — stricter than activation's "touches at
least one" rule, so an assertion spanning two traditions (a Correspondence) is never silently absorbed
into either lens's own reading. Each lens returns a `LensProjection`: preferred entities, relation
families and operator ids actually drawn from its own admitted assertions, a `RankingFeature` per
assertion carrying its own `lens_relevance` axis, a layout built and checked (`check_invariants`) from
each topology the lens names, its provenance (the assertion ids it drew on) and a copy of each of those
assertions' epistemic axes at projection time. The result is positionally aligned with the plan's active
lenses: an activation the engine could not honour (an unregistered lens, a version mismatch) is `None`
at that position, never silently dropped.

`PolicyValidator.validate(plan, projections, assertions)` refuses five ways, returning refusals rather
than raising: L1, an activation with no stated reason (or only whitespace); L2, a `None` position
(unregistered lens or version mismatch); L3, anything at a position that is not a `LensProjection` (a
canonical record standing in for one, most concretely); L4, a projection whose carried axis copy differs
from the live, approved assertion's own axes, in either direction; L5, a projection naming an
identity-like operator (the epistemic bridge layer's own vocabulary, reused) whose preferred entities
span more than one tradition, unless an approved, academically grounded assertion reaching every one of
those traditions is among the projection's own provenance (the same layer's cross-tradition-identity
bridge refusal, reused).

The two registered lenses draw on the mathesis registries as declared: `PythagoreanHarmonyLens` on
`pythagorean.ratios` (both the primitive and the operator set), laid out through the HarmonicRatio and
MusicalTable topologies; `LullianCombinatoryLens` on Figure A (`lull.figure_a`) and Figure T
(`lull.figure_t`), laid out through the RotatingWheel and RelationalWheel topologies, carrying the
guardrail that a wheel is not a Lullian relation unless Figure T grounds it.

## What a projection is, and is not

A `LensProjection` is derived and regenerable (`regenerable=True`, a `basis` stating what it was
computed from, exactly the shape the epistemic layer's own `RankingFeature` already uses for
non-canonical display material). It is never a `CanonicalRecord`: no repository in `holomind.persistence` or
`holomind.distiller` accepts one, checked both by reflection over every write method's own declared
type and by a real attempted insert, which fails before any SQL is ever sent. It carries no truth score:
its ranking features are a copy of an assertion's own `lens_relevance` axis, never a synthesised
confidence. It never elevates `historical_evidence`, or any other axis — `PolicyValidator` compares the
carried copy against the live assertion on every validation. It never merges two traditions' readings
into one unless an approved, academically grounded Correspondence is present to license it, and even
then the merge is a projection-level relation, not a rewritten assertion.

## Activation rule and conflict policy

A lens activates when the seed references one of its own primitive or operator sets, by registry id or
by set slug; an explicit user override is recorded verbatim, whether it forces a lens on or suppresses
one the seed would otherwise have activated. `conflict_policy` is fixed at
`keep_facets_separate_unless_explicit_correspondence`: two lenses over the same seed keep separate
provenance, separate preferred entities and their own relation families, and never one merged reading,
unless an approved Correspondence names the bridge.

## Consequences

A later presentation layer can consume `LensProjection`s and `LensRefusal`s to render more than one
reading of the same canonical state side by side, with an explanation for every activation and every
refusal. `to_lens_reference` serialises an activation's `lens_id`, `version`, `activation_reason` and its
registry reference into the pinned `lens_reference_v1` contract shape for that consumer.

## Deliberately not decided

This decision does not add an LLM planner (the planner here is rule-based over registry sets only), a
visual layout engine, a third lens (Kircher, Bruno, the Yi Jing — later, separate work), or persistence
for a projection of any kind — a projection is computed fresh every time it is needed. It also does not
resolve what a later presentation layer does with two disjoint projections of the same seed.
