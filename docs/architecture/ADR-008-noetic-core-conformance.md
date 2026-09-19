# ADR-008: Noetic core conformance — effective default and HOLISTIC_NOETIC_SYNTHESIS

## Context

The epistemic charter and the pinned mode vocabulary already named `NOETIC_PERENNIAL` as the holistic
reading and the second constitutional rule (noetic correspondence is never evidence of historical
dependence). Two gaps stood between that frozen intent and what the code actually did. First, no entry
point applied `NOETIC_PERENNIAL` unless a caller passed it explicitly: `view` and `LensPlanner.plan` both
required a mode argument, so the holistic reading was reachable but never the one a caller got by doing
nothing. Second, the holistic reading's own synthesis stayed a bare seed statement and a facet-provenance
map (`Synthesis`, still in place, unchanged in shape but for one field): a real composition over admitted
bridges, differences, limits and an integrated configuration did not exist as a value anyone could read,
test or hand to a later consumer.

## Decision

### The effective default

`DEFAULT_EPISTEMIC_MODE` is a constant defined beside `resolve_mode`, conceptually adjacent to the pinned
`EPISTEMIC_MODE` vocabulary but never a member of it, and never itself part of the generated vocabulary
module (that module is rendered from the pinned contracts and carries no local addition of its own).
`resolve_mode(override)` is the one place a run turns an optional external choice into the mode it
applies: `None` resolves to the default, a pinned member resolves to itself, and anything else is refused
by name -- naming the offending value and the vocabulary, never silently substituted. `view` and
`LensPlanner.plan` both default their own `mode` parameter to `DEFAULT_EPISTEMIC_MODE`, so a caller who
supplies no override gets `NOETIC_PERENNIAL` without asking for it by name; a caller who does supply an
override keeps getting exactly that mode, refused by `view`'s own vocabulary check if it is not a pinned
member. Every call site that already passed a mode explicitly is unaffected. The applied mode is carried
on every derived record that names one: `ModeView.mode`, `LensExecutionPlan.mode`, `Synthesis.mode` (a
newly required field), and `HolisticSynthesis.mode`.

### HOLISTIC_NOETIC_SYNTHESIS

`compose_synthesis(view, assertions, *, seed_ids=None, projections=(), bridges_admitted=None)` is a pure,
deterministic function -- no database read, no network, no LLM -- over one mode's own `ModeView` and the
assertions it was computed from. It never mutates canonical state and is never itself persisted. It
returns a `HolisticSynthesis` with seven sections:

- **seed_ids** -- the caller's own seed, or else the sorted intersection of participant entity ids shared
  by every contributing assertion; never a concatenation of statements.
- **readings_by_facet** / **readings_by_lens** -- the view's own facet readings, and the assertion ids
  named by whatever `LensProjection`s the caller supplied, keyed by lens id; a projection never adds
  evidence of its own.
- **bridges** -- an approved relating assertion (`corresponds_to`, `harmonizes_with`, `mirrors`,
  `combines_with`, `encodes`, `manifests_as`) admitted as evidence by the same view, connecting at least
  two distinct contributing readings, and not refused by any of the existing bridge-refusal predicates.
- **differences** -- every pair of contributing assertions that shares a participant and differs in
  facet, grounding mode or claim type, computed, never inferred, and never suppressed.
- **limits** -- each contributing assertion's own interpretation boundary, plus every mode refusal and
  every bridge refusal the composition encountered, named by id.
- **configuration** -- an ordered, derived `SynthesisConfiguration` of `(assertion_id, facet, lens_id,
  role)` members plus the relating bridge ids: the integrated result a later layer consumes.
- **provenance** -- one entry per contributing assertion (facet, lens ids, citation ids), disjoint and
  exactly covering `readings_by_facet`'s own union.

`partial_reason` is set, with the rest of the result still returned, when fewer than two distinct approved
contributions exist, when no common seed can be established, or when the mode itself emits no synthesis
(`COMPARATIVE`, `SOURCE_LITERAL`, `ACADEMIC_HISTORICAL` and `CREATIVE_GENERATIVE` all still yield readings,
differences and limits, never a fabricated synthesis). `derivation_key` covers the mode, the seed ids, the
contributing assertion ids, the supplied projections' lens ids and the admitted bridge ids, so two
compositions over equal inputs in any order are byte-identical.

## What stays derived

`Synthesis` on `ModeView` is unchanged in every field but the newly added `mode`; it is not replaced by
`HolisticSynthesis`. `HolisticSynthesis`, `SynthesisReading`, `SynthesisBridge`, `SynthesisDifference`,
`SynthesisLimit` and `SynthesisConfiguration` are all regenerable, non-canonical values -- the same
standing `RankingFeature` and `LensProjection` already have: no repository accepts one, and none of them
is a `CanonicalRecord`. Bridge admission still runs through the existing, unmodified B1-B6 predicates;
their own mode-awareness is later, separate work. No new epistemic mode, facet, ontology member or CDM
field is introduced anywhere in this decision.

## Consequences

An entry point that takes no override now behaves as the charter always described it: the holistic
reading is what a caller gets by doing nothing, and `HOLISTIC_NOETIC_SYNTHESIS` is a value a later layer
(a run record, a rendering surface) can actually read, diff and regenerate rather than a name with no
computation behind it.

## Deliberately not decided

This decision does not give bridges their own mode-awareness, does not populate `LensRecord.epistemic_mode`,
does not add a run record or a rendering surface for `HolisticSynthesis`, and does not test mystical
experience itself -- each is later, separate work.
