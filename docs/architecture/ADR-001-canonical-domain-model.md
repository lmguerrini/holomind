# ADR-001: Canonical domain model

## Context

HoloMind needs a stable representation of source material, meaning, evidence, and derived descriptions that can be
used without choosing a database or a processing runtime.

## Decision

The canonical model has five layers: documentary, semantic, epistemic, derived, and application. Closed shared
vocabularies are generated from the pinned contracts. Internal vocabularies retain a third answer only when the value
can genuinely be undetermined; lifecycle and selection vocabularies use their named states instead.

Record identity is minted independently of content. Content and derivation hashes support comparison and
reproducibility but never replace identity; aliases are carried by records. Citations locate material by content digest
and byte range, while human anchors remain useful reading aids. Records separate validity time from recorded time.

Assertions are n-ary and configurations preserve ordered participant positions. Epistemic status is six typed axes,
not a confidence scalar. Shared vocabularies are generated from the pinned contracts checkout.

Records are strict: a value must already be the declared type, not merely coercible to it. JSON-shaped input at an
import boundary is validated in JSON mode, so a real array is accepted where a record declares a tuple.

## Consequences

Consumers can validate immutable records before choosing storage or projections. Contract projections remain small and
explicit, while a corrected statement can supersede an earlier record without altering it.

## Deliberately not decided

This decision does not choose persistence, migrations, retrieval, ranking, review workflow, projection behavior, or
how applications compute from typed shells.
