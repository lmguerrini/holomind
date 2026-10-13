"""JSON-safe Lens readings for one exported assertion set.

``project_lenses(assertions, registries)`` returns::

    {
        "global_meta_topology": str,
        "mode": str,
        "lenses": {
            lens_id: {
                "label": str,
                "status": "active" | "inactive" | "refused",
                "reason": str,
                "rule": {declared_field_name: verbatim_text},
                "assertions": [assertion_id, ...],
                "operators": {assertion_id: [operator_id, ...]},
                "layout": [JSON-safe LensLayout, ...],
                "provenance": [assertion_id, ...],
                "derivation_key": str | None,
                "refusals": [verbatim_refusal_message, ...],
            },
        },
    }

An active entry contains an executed, policy-accepted LensProjection. Its
``assertions`` are the projection's sorted ordinary provenance ids, and its
``operators`` name only the operators each drawn assertion itself names.
``layout`` comes from the projection, whose Lens function uses ``build_layout``;
an empty layout is meaningful, including for a Lullian reading without
Figure-T grounding. An inactive or refused entry carries no projection data.
``reason`` is the runtime's activation, inactivity, or first refusal message.
``refusals`` retains every applicable runtime refusal message in order.

The LensRecord currently declares its interpretive rule in
``interpretation_boundary``. The ``rule`` mapping preserves that field name
and text verbatim; it also preserves ``rule`` or ``description`` if a future
LensRecord declares either. This function performs no I/O and changes no
canonical record.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ...domain.epistemic import Assertion
from ...epistemic.modes import DEFAULT_EPISTEMIC_MODE
from ...mathesis.interfaces import LensRecord
from ...mathesis.lens_runtime import (
    ExecutionEngine,
    LensPlanner,
    LensProjection,
    LensRefused,
    PolicyValidator,
    default_lens_functions,
    own_operator_ids,
)
from ...mathesis.registry import Registries


def _empty_entry(record: LensRecord) -> dict[str, Any]:
    declared_rule = {
        field: value
        for field in ("rule", "description", "interpretation_boundary")
        if isinstance(value := getattr(record, field, None), str)
    }
    return {
        "label": getattr(record, "name", None) or record.id,
        "status": "inactive",
        "reason": "",
        "rule": declared_rule,
        "assertions": [],
        "operators": {},
        "layout": [],
        "provenance": [],
        "derivation_key": None,
        "refusals": [],
    }


def _refuse(entry: dict[str, Any], messages: list[str]) -> None:
    if not messages:
        raise RuntimeError("the Lens runtime refused execution without a reason")
    entry["status"] = "refused"
    entry["reason"] = messages[0]
    entry["refusals"] = messages


def project_lenses(
    assertions: Sequence[Assertion], registries: Registries
) -> dict[str, Any]:
    """Execute the registered Lenses over exactly the assertions supplied.

    The caller selects the internal or public assertion set. Sorting by id
    makes the planner's seed and derivation keys independent of input order.
    A duplicate id remains a runtime error: LensPlanner refuses it by name.
    Unexpected execution errors also propagate rather than becoming invented
    inactive readings.
    """
    ordered = tuple(sorted(assertions, key=lambda assertion: assertion.id))
    plan = LensPlanner.plan(
        ordered, registries, mode=DEFAULT_EPISTEMIC_MODE
    )
    entries = {
        record.id: _empty_entry(record)
        for record in sorted(registries.lenses, key=lambda record: record.id)
    }
    records_by_id = {record.id: record for record in registries.lenses}

    for inactivity in plan.inactive_lenses:
        entries[inactivity.lens_id]["reason"] = inactivity.reason

    try:
        projections = ExecutionEngine.execute(
            plan,
            ordered,
            registries,
            lens_functions=default_lens_functions(),
        )
    except LensRefused as error:
        # The engine refuses the entire plan before any Lens function runs.
        messages = [refusal.message for refusal in error.refusals]
        for activation in plan.active_lenses:
            _refuse(entries[activation.lens_id], list(messages))
    else:
        refusals = PolicyValidator.validate(
            plan, projections, ordered, registries
        )
        assertions_by_id = {assertion.id: assertion for assertion in ordered}

        for activation, projection in zip(
            plan.active_lenses, projections, strict=True
        ):
            entry = entries[activation.lens_id]
            messages = [
                refusal.message
                for refusal in refusals
                if refusal.lens_id is None
                or refusal.lens_id == activation.lens_id
            ]
            if messages:
                _refuse(entry, messages)
                continue

            if not isinstance(projection, LensProjection):
                raise RuntimeError(
                    "the Lens runtime returned a projection its validator did "
                    "not accept or refuse"
                )

            drawn_ids = sorted(projection.provenance)
            record = records_by_id[activation.lens_id]
            entry.update(
                status="active",
                reason=activation.activation_reason,
                assertions=drawn_ids,
                operators={
                    assertion_id: list(
                        own_operator_ids(
                            assertions_by_id[assertion_id],
                            record,
                            registries,
                        )
                    )
                    for assertion_id in drawn_ids
                },
                layout=[
                    layout.model_dump(mode="json")
                    for layout in projection.layout
                ],
                provenance=list(projection.provenance),
                derivation_key=projection.derivation_key,
            )

    return {
        "global_meta_topology": plan.global_meta_topology,
        "mode": plan.mode,
        "lenses": entries,
    }
