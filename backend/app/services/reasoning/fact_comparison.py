from __future__ import annotations

from uuid import NAMESPACE_URL, uuid5

from backend.app.schemas.reasoning_facts import (
    FactComparison,
    FactConflict,
    ReasoningFact,
)

_CROSS_SOURCE_PAIRS = (
    ("claim.amount", "receipt.total_amount", "CLAIM_DOCUMENT_AMOUNT_MISMATCH"),
    ("claim.currency", "receipt.currency", "CLAIM_DOCUMENT_CURRENCY_MISMATCH"),
    ("claim.expense_date", "receipt.transaction_date", "CLAIM_DOCUMENT_DATE_MISMATCH"),
    ("claim.merchant", "receipt.merchant_name", "CLAIM_DOCUMENT_MERCHANT_MISMATCH"),
)


def compare_facts(facts: tuple[ReasoningFact, ...] | list[ReasoningFact]) -> FactComparison:
    conflicts: list[FactConflict] = []
    grouped: dict[str, list[ReasoningFact]] = {}
    for fact in facts:
        grouped.setdefault(fact.field, []).append(fact)

    for field, candidates in grouped.items():
        eligible = [
            item for item in candidates
            if item.normalized_value is not None
            and item.extraction_status in {"extracted", "conflicting"}
        ]
        values = tuple(sorted({item.normalized_value for item in eligible if item.normalized_value is not None}))
        explicitly_conflicting = any(item.extraction_status == "conflicting" for item in candidates)
        if len(values) > 1 or explicitly_conflicting:
            ids = tuple(sorted((item.fact_id for item in candidates), key=str))
            group_id = uuid5(
                NAMESPACE_URL,
                f"ruletrace:conflict:{field}:{','.join(sorted(str(item) for item in ids))}",
            )
            conflicts.append(
                FactConflict(
                    conflict_group_id=group_id,
                    field=field,
                    fact_ids=ids,
                    normalized_values=values,
                    reason_code="FACT_CANDIDATES_CONFLICT",
                )
            )

    for left_field, right_field, code in _CROSS_SOURCE_PAIRS:
        left = [
            item for item in grouped.get(left_field, ())
            if item.normalized_value is not None and item.extraction_status == "extracted"
        ]
        right = [
            item for item in grouped.get(right_field, ())
            if item.normalized_value is not None and item.extraction_status == "extracted"
        ]
        left_values = {item.normalized_value for item in left}
        right_values = {item.normalized_value for item in right}
        if len(left_values) == len(right_values) == 1 and left_values != right_values:
            ids = tuple(sorted((item.fact_id for item in (*left, *right)), key=str))
            field = f"{left_field}|{right_field}"
            group_id = uuid5(
                NAMESPACE_URL,
                f"ruletrace:conflict:{field}:{','.join(sorted(str(item) for item in ids))}",
            )
            conflicts.append(
                FactConflict(
                    conflict_group_id=group_id,
                    field=field,
                    fact_ids=ids,
                    normalized_values=tuple(sorted((*left_values, *right_values))),
                    reason_code=code,
                    cross_source=True,
                )
            )
    conflicts.sort(key=lambda item: (item.field, str(item.conflict_group_id)))
    return FactComparison(conflicts=tuple(conflicts))
