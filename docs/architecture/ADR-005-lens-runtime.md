# ADR-005: Lens runtime — PythagoreanHarmonyLens, LullianCombinatoryLens, YiJingTransformationLens and BrunianMemoryLens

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
`Assertion` rows and bare concept ids — and first refuses, by name, a duplicate assertion id among the
seed's own `Assertion` rows (mirroring the engine's own admitted-pool guard below), before computing
anything from it. Once every id is confirmed unique, it narrows the seed's `Assertion` rows through the
epistemic layer's own `view(seed_assertions, mode)`: activation, `excluded_seed_ids` and the corpus
revision digest are all derived exclusively from the unique admitted objects the view returns, never by
re-scanning the raw seed against an admitted-id set (a bare concept id carries no status of its own, so
it is never subject to this narrowing); a non-admitted seed assertion is recorded on the plan as an
`excluded_seed_ids` entry, with why. It then activates every registered lens whose primitive or operator
sets the *admitted* material touches: a participant entity id or concept id equal to a real primitive or
operator registry id, or equal to a set slug named directly. Matching is deliberately never done on the
*value* of a normalized relation family alone (`predicate.relation_family` is still one of the touched
values, it simply never resolves to a registry id or a set slug): two lenses can share a relation family
in their own vocabulary (`harmonize` and `concordantia` both normalize to `harmonizes_with`), and
activating a lens purely because a shared family appears would be the invented, cross-tradition bridge
the conflict policy exists to refuse. An explicit `user_override` names a lens id to force on (with a
reason recorded verbatim) or `"-" + lens_id` to suppress it, whatever the seed touches; forcing on a lens
id the registry does not know is refused at planning, rather than recorded as a placeholder activation
for `PolicyValidator` to catch later. The result is a `LensExecutionPlan` — a runtime model distinct from
the computation-free domain shell of the same name, which stays untouched — carrying one
`LensActivation` per active lens and a `derivation_key`: a sha256 over the canonical JSON of the seed's
ids, the active lenses' ids and versions, `corpus_revision_digest`, `registries_digest`, the mode, and the
override. `corpus_revision_digest` is a content digest of the admitted seed assertions actually
considered (their ids, statements, predicates, participants, axes, status, grounding mode, claim type,
reading layer, noetic facet, visibility and, per citation, its id together with the locator fields it
resolves to — manifestation id, content digest, byte range and human anchor) — the corpus revision of
this plan. Under canonical inputs (citation rows are append-only; a corrected citation is a new id), two
revisions differing in even a citation's own bytes never share this digest. `registries_digest` is the
separate digest of the whole registry contents, kept in its own field, so a change to either one is never
lost inside the other.

`ExecutionEngine.execute(plan, assertions, registries)` first calls
`PolicyValidator.validate_plan(plan, registries)` and raises `LensRefused` on any L1 or L2 finding,
before a single lens function ever runs — the planner → validator → engine order. L2 now includes the
registries digest: `validate_plan` (and so `execute`) refuses when `registries_digest_of(registries)`
does not match the plan's own `registries_digest`, so a caller cannot plan against one registries value
and execute or validate against a drifted one. Past that gate, the engine refuses a duplicate assertion
id among `assertions` outright (an id is unique by construction in canon), narrows the unique input to
the mode's own admitted evidence (the epistemic layer's `view`), and draws its pool from that admitted
view's own objects, never by a second, id-based re-scan of the raw input a duplicate could otherwise
exploit. For each active lens it then calls that lens's `project` function over the admitted pool. A lens
draws only on an assertion every one of whose participants belongs to its own primitive or operator sets
— stricter than activation's "touches at least one" rule, so an assertion spanning two traditions (a
Correspondence) is never silently absorbed into either lens's own reading. Each lens returns a
`LensProjection`: preferred entities, relation families, and operator ids read from each drawn
assertion's own operator (its registry id or declared name — never inferred from a relation family
shared with another tradition), a `RankingFeature` per assertion carrying its own `lens_relevance` axis,
a layout built and checked (`check_invariants`) from each topology the lens names, its provenance (the
assertion ids it drew on), a copy of each of those assertions' epistemic axes at projection time, and a
`passage_locators` tuple of `Locator`s (manifestation digest and byte range) filled deterministically
from the citations of the assertions it drew, ordered by assertion id then citation id. Its
`derivation_key` covers the plan's own key, the lens's topology parameters, and the lens's drawn
assertion ids and their content digest, so two projections whose drawn content differs never share a
key even under an unchanged plan. The result is positionally aligned with the plan's active lenses: an
activation the engine could not honour (a registered lens with no `project` function registered for it —
an unregistered lens or a version mismatch is refused earlier, at `validate_plan`) is `None` at that
position, never silently dropped.

`PolicyValidator.validate_plan(plan, registries)` refuses L1 (an activation with no stated reason, or
only whitespace) and L2 (the plan names a lens the registry does not carry, or whose version does not
match, or the registries have drifted from the plan's own digest) before execution.
`PolicyValidator.validate(plan, projections, assertions, registries)` checks the same L1/L2 over the
executed result — plus, independently, that any non-None projection sits at an activation the registry
still carries at the matching version, and that its own `lens_id`/`version` match its positional
activation exactly — plus L3–L5: L3, anything at a position that is not a `LensProjection` (a canonical
record standing in for one, most concretely); L4, a projection whose `provenance_axes` is incomplete or
extra against its own `provenance`, names an ordinary or correspondence provenance id that the plan's own
mode does not admit as evidence (every such id is resolved against `view(assertions, plan.mode)` — the
same unique, admitted narrowing the planner and the engine already apply, never the raw sequence handed
in — so a candidate row, an excluded Correspondence, or a row admitted only under a different mode is
refused here), carries an axis copy that differs from the live, approved assertion's own axes in either
direction, or carries a `RankingFeature` named after an epistemic axis whose value diverges from that
same live axis; L5, a projection naming an identity-like operator (the epistemic bridge layer's own
heuristic, reused, resolved through the registries so a registry-id-shaped operator is recognised the
same way a bare operator name already is) whose preferred entities span more than one tradition —
including a merge naming more than one distinct entity id the registry does not shape into a recognised
tradition at all, refused outright the same way the bridge layer's own heuristic over-refuses a CDM
participant with no tradition of its own — unless an approved, academically grounded Correspondence
assertion (`predicate.relation_family == "corresponds_to"`) reaching every one of those (recognised)
traditions is among the projection's own `provenance` or `correspondence_provenance` — and, independently,
an assertion id appearing in the ordinary `provenance` of more than one projection at once: a
Correspondence grounding a merge belongs in the merged reading's own `correspondence_provenance` field,
never duplicated into two lenses' ordinary provenance.

The four registered lenses draw on the mathesis registries as declared: `PythagoreanHarmonyLens` on
`pythagorean.ratios` (both the primitive and the operator set), laid out through the HarmonicRatio and
MusicalTable topologies; `LullianCombinatoryLens` on Figure A (`lull.figure_a`) and Figure T
(`lull.figure_t`), laid out through the RotatingWheel and RelationalWheel topologies, carrying the
guardrail that a wheel is not a Lullian relation unless Figure T grounds it: the two wheel topologies are
emitted, and the basis says so, only when at least one drawn assertion's own operator names a registered
Figure-T operator; otherwise the projection carries no layout at all, and its `basis` says why;
`YiJingTransformationLens` on the admitted lines (`yijing.lines`) and trigrams (`yijing.trigrams`) and on
the `yijing.transformations` operator set, laid out through the StateTransitionMatrix topology; and
`BrunianMemoryLens` on the wheel letters (`bruno.wheels`) and the `bruno.memory` operator set, laid out
through the RotatingWheel and SymbolicMemory topologies. The amendment below records what the Yi Jing and
Brunian lenses themselves execute.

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
then the merge is a projection-level relation, not a rewritten assertion. Its `passage_locators` invent
no address of their own either: each one is `holomind.provenance.locator.Locator.from_citation` of a
citation already carried by an assertion the projection drew on, the same locator shape every other
passage address in the product uses.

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

*(Bruno and the Yi Jing are promoted from "later, separate work" to implemented primary lenses by the
amendment below; Kircher, Sefer Yetzirah and Aesthetic Coherence remain future, contextual work.)*

## Amendment: four primary lenses, no lens truth mode, and the plan's meta-topology

Three changes over the decision above, none of which alters `ExecutionEngine`'s shape or
`PolicyValidator`'s L1–L5 semantics.

**Four primary lenses, each executing a real operator.** `YiJingTransformationLens` and
`BrunianMemoryLens` join `PythagoreanHarmonyLens` and `LullianCombinatoryLens` as registered,
executing lenses; `default_lens_functions()` now returns four. Every `LensProjection` gains
`results: tuple[OperatorResult, ...]` — `OperatorResult(operator_id, inputs, outputs)`, ordered by
operator id then inputs and bound into `projection_derivation_key` — carrying the lens's own real
operator execution over the material it drew: `PythagoreanHarmonyLens` runs `rank_by_ratio` over the
seed's own drawn ratios and `harmonize` (compose) over each consecutive pair of the ranked sequence;
`LullianCombinatoryLens` runs `generate-combinations` over the seed's own drawn Figure A letters
(pairs, and `chamber_size`-chambers read through the operator's own declared `readings` rotations of
the wheel's own ring), gated the same way its layout already is — no Figure-T grounding, no result;
`YiJingTransformationLens` runs the doubling generation from the two admitted lines to the eight
trigrams and `change-line` for every position of every drawn trigram, both through two new pure
staticmethods, `StateTransitionMatrix.generate` and `StateTransitionMatrix.transition`;
`BrunianMemoryLens` runs `rotate-wheel` (one step over the wheel's own ring) and `compose-image`
(`SymbolicMemory.compose` of each drawn letter's own locus on every ring, exterior to interior, into
that letter's one composite address) over the seed's own drawn wheel letters — `place-in-locus` is a
further registered operator of `bruno.memory` that no lens executes today. No lens returns a
placeholder or another lens's results: One Seed N Lenses at N = 4 (`golden/lenses/fixtures.json`, now
seven synthetic assertions over the four traditions) requires every pair of the four projections to
carry pairwise different `results` as well as disjoint provenance, preferred entities and relation
families.

Bruno's own population is bounded to what the source
actually attests: five letters (A–E) worked through explicitly before the source states the rest follow
the same institution, order and judgment, not the fuller alphabet a complete Ars memoriae wheel would
eventually carry. The source itself prints these rings as fixed, immobile circles, not rotating; the
`rotating_wheel` topology and `rotate-wheel` operator are reused here as this project's own structural
container for a ring of positions (the same reuse discipline `hm.topology.lull-relational-wheel` already
states for its own project schema), never a claim that the source calls this specific device rotating.

**A lens carries no truth mode.** `LensRecord.epistemic_mode` is deprecated to
`EpistemicMode | None = None`; `RegistryValidator` refuses a non-None value by name (a lens carries no
truth mode of its own — the run's mode is the plan's, as it already was in `LensExecutionPlan.mode`
above). No consumer ever read the field; a grep test over the package pins that absence.

**The plan carries the meta-topology it orients toward.** `LensExecutionPlan.global_meta_topology:
Literal["indra_huayan"] = "indra_huayan"` joins `mode` on the runtime plan, bound into
`derivation_key` the same way every other plan field is; the computation-free domain shell
(`holomind.domain.application.LensExecutionPlan`) is realigned to the plan it stands for
(`lens_ids: tuple[CanonicalId, ...]`, `input_ids`, `mode: EpistemicMode`, `global_meta_topology`) — a
shell alignment, not a new record type.

## Ownership on real approved knowledge, an explained inactive set, and a truthful exclusion reason

Three further changes, again none of which alters `ExecutionEngine`'s shape, `PolicyValidator`'s L1–L5
semantics or the plan's own derivation-key inputs.

**Ownership admits the anchor an approved assertion actually carries.** Every approved assertion on the
working canon names the Work it was read from as a participant beside the registry ids it touches, and
several name only a lens's own topology plus that Work. The former ownership rule required *every*
participant of an assertion to belong to a lens's own primitive or operator sets, so an assertion
carrying a Work anchor beside its own tradition's letters was owned by nothing at all: activation fired,
but a lens drew and projected nothing real. `lens_owns_assertion` now asks a narrower question: an
assertion is owned by a lens when it carries at least one registry-shaped participant — a
`hm.primitive.*`, `hm.operator.*` or `hm.topology.*` id, or a primitive-set or operator-set slug any
registered lens declares, which is the same shape activation already admits as a touch — and every
registry-shaped participant it carries — never a non-registry one such as the Work, a tradition or a
concept id — is a member of that lens's own primitive sets, operator sets or declared topologies, the
lens's own set slugs counting as members of its own sets. A registry-shaped participant of another
tradition still disqualifies exactly as before, so a Correspondence spanning two traditions is still
never silently absorbed into either lens's own reading; an assertion naming only non-registry
participants is still owned by nothing. `matched_references` is widened the same way, so a touched
topology id a lens itself declares activates it, the same as a touched primitive or operator id already
does. `LullianCombinatoryLens` gains one further real computation from this: when a drawn assertion
names the rotating-wheel topology directly, it runs `generate-combinations` a second, independent way —
over the wheel's own declared letter count and the operator's own declared `chamber_size`/`readings`
limits, through `mathesis.lull.count_chambers` — reporting the triad and chamber counts the admitted
Ars Combinatoria population actually supports, never a copied constant; a seed naming both a Figure-T
operator and the topology directly carries both results, distinguished by their own `inputs`.

**Every registered lens is accounted for, active or not.** `LensExecutionPlan` gains
`inactive_lenses: tuple[LensInactivity, ...]` (`lens_id`, `version`, `reason`), filled by `LensPlanner`
for every registered lens absent from `active_lenses`: a lens a `user_override` suppressed carries
"suppressed by user override"; a lens the admitted seed simply never touched names its own untouched
primitive sets, operator sets and topologies. Every registered lens appears exactly once across the two
tuples. The field is not folded into `derivation_key` — it is fully determined by fields the key already
binds (the registries digest, the admitted seed and the override), so hashing it again would only
repeat what the key already covers, never add anything a change to any of those inputs could not
already move.

**An exclusion reason names what actually happened.** `LensPlanner`'s own fallback wording for a seed
assertion the admitted view withheld without a row-level explanation of its own used to read the row's
*status*, even for an approved row a mode's general policy withheld for reasons having nothing to do
with its status: on the admitted Ars Combinatoria population, most approved rows read this way under
`ACADEMIC_HISTORICAL`, each one blaming its own approval for a decision the mode made about its
`claim_type` and `grounding_mode` instead. The fallback now says what actually happened: an approved row
the view names no row-level refusal for reads "approved, but mode `<mode>` does not admit it as evidence
(`claim_type` …, `grounding_mode` …)"; a genuinely non-approved row keeps the original status wording. A
row-level message from the mode's own view, when one exists, still wins over either wording.
