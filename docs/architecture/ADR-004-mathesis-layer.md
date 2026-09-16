# ADR-004: Mathesis layer — registries and topology library

## Context

Several historical systems of thought (Pythagorean ratio theory, the Lullian Art, and others still to
be added) describe reusable primitives, operators and abstract structures that later interpretive
lenses draw on. HoloMind needs a place to declare these as versioned, checkable registry entries,
separate from any one lens's interpretation of them and separate from how any of it is ever drawn.

## Decision

`holomind.mathesis` declares five versioned interfaces as `CanonicalRecord` subclasses with closed key
sets: `PrimitiveRecord`, `OperatorRecord`, `TopologyRecord`, `LensRecord` and `MetricRecord`. All five
carry the same provenance fields — typed historical and computational confidence, `reviewed_by`,
`golden_tests`, `validation_status`, `synthetic`, and a tuple of `SourcePassage` references, each either
resolved to a HoloMind citation id or explicitly `pending_citation=True` — never both, never neither: a
topology, a lens or a metric entry is provenanced the same way a primitive is, not exempted because it
is structural, interpretive or computed rather than lexical. A `LensRecord` names the primitive sets,
operator sets, topologies and metrics a lens draws on; it is a registry entry only, not an execution
plan.

Every identifier-shaped field of every interface is typed by a pinned pattern, never as a bare string:
a set reference (`primitive_set`, `operator_set`, `applies_to`, `primitive_sets`, `operator_sets`) is a
`SetSlug`; a record reference is a `CanonicalId` further shaped by the id rule of the kind it names
where that kind is fixed (`LensRecord.topologies` entries are `hm.topology.<slug>`, `LensRecord.metrics`
entries `hm.metric.<slug>`), and `MetricRecord.inputs`, whose kind is not fixed (a metric may read a
primitive, an operator or a topology), must still be shaped `hm.<kind>.<slug>`; a golden-test name is a
`TestName` (`test_` followed by lowercase letters, digits and underscores); the key of a dict field
naming a parameter (`OperatorRecord.limits`, `TopologyRecord.parameters`) is a `ParameterName` (a
lowercase letter followed by up to 63 lowercase letters, digits or underscores), and a parameter's
string value carries the identifier pattern, since it is an identifier of the topology's own structure
or a member of one of its closed vocabularies. The only bare-string fields are free text with a minimum
length of one, each named in an explicit manifest the tests check in both directions against
reflection; a dict key is described in that manifest like any other string, never exempted. No field of
any record admits a NUL character: the shared `MathesisRecord` base refuses one by field name, in free
text and in identifiers alike, because the identifier pattern itself forbids whitespace only; and a
tuple of references on a record (`golden_tests`, `applies_to`, `primitive_sets`, `operator_sets`,
`topologies`, `metrics`, `inputs`) is a set, so the same base refuses a repeated member by field name.
What is pinned is the shape: whether a reference resolves to an entry in another registry is not
checked by this layer (see "Deliberately not decided").

`holomind.mathesis.topologies` is a small library of ten operational structures (rotating wheel,
relational wheel, hierarchical tree, state transition matrix, generative alphabet, harmonic ratio,
symbolic memory, correspondence network, musical table, holographic network) plus one topology,
symbolic compression, that is defined but declared `deferred`: its `check_invariants` raises
`NotImplementedError` rather than pretending to check something not yet designed. `deferred` is
admitted for that kind and no other, and `NotImplementedError` is tolerated at load time only for a
deferred entry: an active entry whose checker is not implemented is refused by name, never loaded past.
Each topology class is a plain value object with a `check_invariants` classmethod that raises a
`TopologyInvariantError` naming the one invariant an instance violates, and an abstract `_check_table`
that every concrete class must map its check ids onto; nothing about a topology's shape implies how it
is drawn. The hierarchical tree treats its `parents` as a relation, never as a
dictionary: a child declared twice is refused by `single_parent`, and `acyclic` and `all_reachable`
walk every declared edge; `level_count` run on its own refuses a cyclic node by name rather than
looping. The rotating wheel checks membership and multiplicity separately: `same_members` compares each
ring to the declared member set, and `unique_positions` requires each ring to list each member exactly
once. The relational wheel's `declared_direction` enforces exactly its statement: every declared pair
appears in both orientations when the wheel is directed, and no declared pair does when it is not — an
`all`, never an `any`, in both directions. The state transition matrix's `row_rule` and the holographic
node role are closed vocabularies (`boolean` | `rows_sum_to`, `part` | `whole`) at the parameter
boundary, not free identifiers a check tolerates until it reaches an `else` branch.

A `TopologyRecord`'s invariants are its checks. Every topology class declares `SUPPORTED_CHECKS` as
an ordered mapping from check id to the one canonical statement of that check, in the class's own
wording; an active entry's `invariants` is a tuple of `{check, statement}` pairs that must cover every
supported check of its kind exactly once, in the class order, with each statement byte-equal to the
canonical one, and the entry's check ids are derived from those statements (a separate `checks` key
is refused as an unknown field). A deferred entry carries exactly one statement, `check` null and the
closed wording "declared but not yet operational", and no check. `RegistryValidator` refuses a
subset, a duplicate, an unsupported id, a divergent statement, a wrong order and a deferred entry
that names a check, each as a `RegistryRefusal` naming the entry and the offending id or statement,
so the prose cannot outrun enforcement: there is no statement an entry can carry that no check runs
against it. Prose that describes the figure as its source describes it lives in `historical_rule`,
never in `invariants`. Each topology class also declares a strict, closed `Parameters` model
(pydantic, not the bare dataclass) that types every constructor argument — an integer is not a
boolean, a pair is exactly two elements, an identifier carries the pinned identifier pattern, and
every integer (a ratio term, a table or matrix cell, a dimension, a row sum, a declared count) is
bounded by the safe-integer maximum, and no identifier carries a NUL character — so a malformed entry
is refused by name at load time instead of failing opaquely, or worse, silently coercing, inside
`check_invariants`. Every collection of identifiers a topology treats as a set (a ring's positions and
the declared member set of the rotating wheel, the members of the relational wheel, the nodes of the
tree, the states of the matrix, the alphabet, the addresses of the memory, the two sides of the
correspondence network, the rows and columns of the table, the source set, node names and node
projections of the holographic network) refuses a repeated member at the `Parameters` boundary, naming
the field and the member; and where a check's canonical statement speaks of a set ("every pair of
members", "one row per state", "one cell row per declared row", "the declared member set", "a subset
of the source set"), the check enforces the same distinctness itself, so statement and code agree
even for an instance built without its `Parameters` model.

`holomind.mathesis.registry` loads each registry from tracked JSON under `fixtures/mathesis/` and
enforces the population rule: nothing enters by plausibility. The loader itself refuses a file it cannot
read, a file that is not JSON, a file nested too deeply to parse, and a JSON object naming the same key
twice, each by file name. `RegistryValidator` applies the provenance rule to every record type alike:
an entry that carries neither a source passage nor an explicit `synthetic=True` is refused by name, and a
record type that declares no `source_passages`/`synthetic` fields at all is refused as a defect of the
code, never silently passed over. `synthetic=True` is admitted only for a primitive or an operator whose
set starts with `tier0.`; a topology, a lens or a metric carries no set field, so `synthetic` is refused
for it outright. `validation_status="validated"` is admitted only when at least one source passage
carries a resolved `citation_id`: an entry cited by pending references alone stays `declared`. The
validator also refuses a duplicate id, a version that regresses a previously loaded version of the same
id, a topology entry whose parameters violate its class's invariants, and an entry carrying a layout key
anywhere in its tree. `report()` counts every registry, and reports pending citations across all five
twice over, as `entries_pending_citation` (entries carrying at least one pending passage) and
`passages_pending_citation` (the pending `SourcePassage` records themselves), with every pending
entry id listed; nothing is hidden. The first population — the five named Pythagorean ratios and
their two operators, the nine Lullian Figure A principles with the nine Figure T relations and three
combinatorial operators, and the six topologies those two populations and a three-level emanation
schema declare — cites its sources by bibliographic reference (work, part, edition family) and
carries `pending_citation=True` throughout, because the corpus does not carry the passages yet; no
entry invents a citation id to look more finished than it is. Where an entry is a project structure
rather than a figure its source draws, it says so at low historical confidence in its `historical_rule`:
the emanation schema (Robert Grosseteste, De luce, and Plato, Timaeus describe the principle of
emanation, not this seven-node three-level tree); the complete pairwise table over the nine Figure T
principles (Figure T supplies the principles, while Llull's binary chambers belong to the Third Figure
and combine letters, not principles); the deferred symbolic compression (cited to the Alphabet of the
Ars brevis, which writes principles as letters so that combinations can be written compactly); and the
unison (the identity ratio 1:1, listed for completeness, not an interval of the tradition, cited to
Boethius alone). The Lullian combinatorial totals are computed by `count_chambers` from the declared
`letters`, `chamber_size` and `readings`, and the golden witness compares them to an enumeration and
states them once beside that comparison: the totals appear only in tests, never in fixtures or prose.

The layer keeps four things separate that are easy to collapse into one: a historical diagram (what a
source actually drew or described) is not the abstract topology (the checkable structure this layer
declares); the abstract topology is not a lens (an interpretive reading that draws on one or more
topologies, primitive sets, operator sets and metrics); and none of the three is a visual layout
(coordinates, colours, sizes). Every `TopologyRecord` carries a `layout_contract` statement to that
effect, and `RegistryValidator` refuses any entry that smuggles a layout key in regardless.

## Consequences

A later lens runtime, or a projection into a public graph snapshot, can trust that every mathesis
registry entry it reads has already been checked for provenance, versioning and structural validity; it
never needs to re-derive those checks itself. A reviewer can see, from `report()` alone, exactly which
claims still lack a resolved citation.

## Deliberately not decided

This decision does not implement a lens runtime, an execution plan, ranking beyond the Pythagorean
ratio comparator `HarmonicRatio.rank_by_ratio`, a visual layout engine, or persistence for these
registries beyond the tracked JSON files; those remain later, separate work. Nor does it resolve
cross-registry references: a lens's `primitive_sets`, `operator_sets`, `topologies` and `metrics` and a
metric's `inputs` are pinned by shape, not checked against the entries the other registries actually
hold. That resolution is a later concern, to be decided once lenses and metrics are populated.
