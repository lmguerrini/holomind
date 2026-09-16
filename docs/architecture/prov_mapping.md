# PROV-O export mapping

A mapping table only: what a future export would emit for each canonical record kind, in PROV-O terms
(`prov:Entity`, `prov:Activity`, `prov:Agent`). No RDF store, exporter, or serialisation exists yet;
this records the intended correspondence so persistence and provenance keep the fields such an export
would need.

| Record kind | PROV-O class | Notes |
|---|---|---|
| `work`, `edition`, `digital_manifestation` | `prov:Entity` | A manifestation is the entity a citation's byte range resolves against. |
| `citation` | `prov:Entity` | `prov:wasDerivedFrom` the manifestation entity named by `manifestation_id`; `prov:generatedAtTime` from `recorded_at`. |
| `passage_revision`, `translation_segment_revision` | `prov:Entity` | Each revision `prov:wasRevisionOf` the row its `supersedes` column names. |
| `assertion`, `configuration` | `prov:Entity` | `prov:wasAttributedTo` the reviewer or distillation run named in `provenance`; `prov:wasDerivedFrom` each citation in `evidence`. |
| `distillation_run` | `prov:Activity` | `prov:used` the inputs recorded in its `derivation_key`; `prov:generated` the assertions and configurations it produced. |
| `review_decision` | `prov:Activity` | `prov:wasAssociatedWith` `reviewer_id`; `prov:used` `candidate_id`. |
| `author`, `tradition` | `prov:Agent` | Named as `prov:wasAttributedTo` targets, never as a source of the records they are attributed by. |
| `specification_record` | `prov:Entity` | A specification text with its aliases; `prov:wasRevisionOf` the row its `supersedes` column names. The record carries no evidence or agent field of its own, so no derivation or attribution is emitted for it until a later capability adds one. |
| `corpus_revision` | `prov:Entity` | `prov:wasRevisionOf` `parent_revision_id`. |
| `derived_artifact` | `prov:Entity` | `prov:wasDerivedFrom` each digest in `parent_digests`; `prov:wasGeneratedBy` the transform named by `transform_kind`. |
| `projection_event` | `prov:Activity` | The recorded generation of a projection from the canonical store; `prov:used` the record named by `source_id` (the pre-0005 `payload` column stays null and names nothing). |
| `job`, `job_event` | (not exported) | Operational scheduling state, not a claim about the world; it has no PROV-O counterpart. |
