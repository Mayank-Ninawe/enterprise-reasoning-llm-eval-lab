from copy import deepcopy
from decimal import Decimal

import pytest

from backend.app.schemas.policy_rule_ast import (
    COMPARISON_OPERATORS,
    CURRENCY_SCALES,
    FIELD_REGISTRY,
    MAX_ARRAY_CARDINALITY,
    MAX_CONDITION_DEPTH,
    MAX_CONDITION_NODES,
    RuleAstValidationError,
    RuleValidationStatus,
    parse_rule_ast,
    validate_decimal_value,
    validate_field_operator_compatibility,
    validate_rule_configuration,
    validate_rule_kind_configuration,
)


def _ast(rule: dict, applicability=None) -> dict:
    return {
        "schema_version": "policy-rule-ast/1.0",
        "rule": rule,
        "applicability": applicability,
    }


def _comparison(
    field: str = "claim.amount",
    operator: str = "less_than_or_equal",
    value: str | list[str] = "100.00",
) -> dict:
    return {
        "kind": "comparison",
        "field": field,
        "operator": operator,
        "value": value,
    }


def _valid_rules() -> list[dict]:
    condition = _comparison("claim.category", "equals", "Travel")
    return [
        {"kind": "eligibility", "condition": condition},
        {"kind": "category_restriction", "allowed_categories": ["Travel"]},
        {
            "kind": "transaction_cap",
            "amount_field": "claim.amount",
            "limit": "100.00",
            "currency": "USD",
            "operator": "less_than_or_equal",
        },
        {
            "kind": "period_cap",
            "period": "monthly",
            "amount_field": "claim.amount",
            "limit": "500.00",
            "currency": "USD",
            "employee_field": "employee.employee_id",
        },
        {"kind": "currency_restriction", "allowed": ["USD", "EUR"]},
        {
            "kind": "role_scope",
            "roles": ["L4"],
            "as_of_field": "claim.expense_date",
        },
        {
            "kind": "geographic_scope",
            "regions": ["NA"],
            "as_of_field": "claim.expense_date",
        },
        {
            "kind": "required_evidence",
            "document_type": "receipt",
            "minimum_count": 1,
        },
        {
            "kind": "exception",
            "condition": condition,
            "target_rule_ids": ["TRAVEL-01"],
            "effect": "exclude_rule",
        },
        {
            "kind": "approval_requirement",
            "condition": condition,
            "approval_field": "approval.record_status",
            "required_status": "approved",
        },
        {
            "kind": "effective_date_restriction",
            "from": "2026-01-01",
            "through": "2026-12-31",
        },
    ]


def _error_codes(configuration: object) -> set[str]:
    return {issue.code for issue in validate_rule_configuration(configuration).errors}


@pytest.mark.parametrize("rule", _valid_rules())
def test_each_supported_rule_kind_validates(rule):
    result = validate_rule_configuration(_ast(rule))

    assert result.status is RuleValidationStatus.VALID
    assert result.errors == ()


def test_field_registry_marks_authoritative_sources_not_yet_provided():
    assert FIELD_REGISTRY["claim.amount"].availability == "implemented"
    assert FIELD_REGISTRY["receipt.total_amount"].kind == "monetary"
    assert FIELD_REGISTRY["employee.employee_id"].availability == "not_provided"
    assert FIELD_REGISTRY["employee.role"].availability == "not_provided"
    assert FIELD_REGISTRY["employee.geography"].availability == "not_provided"
    assert FIELD_REGISTRY["approval.record_status"].availability == "not_provided"

    result = validate_rule_configuration(_ast(_valid_rules()[3]))

    assert result.status is RuleValidationStatus.VALID
    assert {issue.code for issue in result.warnings} == {"AUTHORITATIVE_FIELD_NOT_PROVIDED"}
    assert result.unavailable_fields == ("employee.employee_id",)


def test_comparison_existence_all_and_any_conditions_validate():
    condition = {
        "kind": "all",
        "conditions": [
            _comparison("claim.amount", "greater_than_or_equal", "10.00"),
            {"kind": "existence", "field": "claim.category", "operator": "exists"},
            {
                "kind": "any",
                "conditions": [
                    _comparison("claim.expense_date", "equals", "2026-03-15"),
                    {
                        "kind": "existence",
                        "field": "receipt.total_amount",
                        "operator": "missing",
                    },
                ],
            },
        ],
    }

    parsed = parse_rule_ast(_ast({"kind": "eligibility", "condition": condition}))

    assert parsed.applicability is None
    assert parsed.rule.kind == "eligibility"


@pytest.mark.parametrize(
    ("operator", "value"),
    [
        ("equals", "10.00"),
        ("not_equals", "10.00"),
        ("greater_than", "10.00"),
        ("greater_than_or_equal", "10.00"),
        ("less_than", "10.00"),
        ("less_than_or_equal", "10.00"),
        ("in", ["10.00", "20.00"]),
        ("not_in", ["10.00", "20.00"]),
    ],
)
def test_every_comparison_operator_is_supported(operator, value):
    result = validate_rule_configuration(
        _ast({"kind": "eligibility", "condition": _comparison(operator=operator, value=value)})
    )

    assert result.status is RuleValidationStatus.VALID
    assert operator in COMPARISON_OPERATORS


@pytest.mark.parametrize("operator", ["exists", "missing"])
def test_existence_node_supports_only_presence_operators(operator):
    result = validate_rule_configuration(
        _ast(
            {
                "kind": "eligibility",
                "condition": {
                    "kind": "existence",
                    "field": "claim.amount",
                    "operator": operator,
                },
            }
        )
    )

    assert result.status is RuleValidationStatus.VALID


def test_comparison_operator_must_match_field_data_type():
    assert "OPERATOR_NOT_PERMITTED_FOR_FIELD" in _error_codes(
        _ast(
            {
                "kind": "eligibility",
                "condition": _comparison("claim.category", "greater_than", "Travel"),
            }
        )
    )


def test_reusable_field_operator_validator_and_rule_kind_validator():
    with pytest.raises(RuleAstValidationError) as error:
        validate_field_operator_compatibility("claim.category", "greater_than")

    assert error.value.code == "OPERATOR_NOT_PERMITTED_FOR_FIELD"
    assert (
        validate_rule_kind_configuration(_valid_rules()[0]).status
        is RuleValidationStatus.VALID
    )


def test_operator_must_match_condition_node():
    assert "OPERATOR_NODE_MISMATCH" in _error_codes(
        _ast(
            {
                "kind": "eligibility",
                "condition": {
                    "kind": "comparison",
                    "field": "claim.amount",
                    "operator": "exists",
                    "value": "10.00",
                },
            }
        )
    )


def test_unknown_rule_kind_has_stable_error_code():
    assert "UNKNOWN_RULE_KIND" in _error_codes(
        _ast({"kind": "arbitrary_expression", "source": "not executable"})
    )


def test_unknown_condition_kind_has_stable_error_code():
    assert "UNKNOWN_CONDITION_KIND" in _error_codes(
        _ast(
            {
                "kind": "eligibility",
                "condition": {"kind": "expression", "source": "not executable"},
            }
        )
    )


def test_unknown_condition_operator_has_stable_error_code():
    assert "UNKNOWN_OPERATOR" in _error_codes(
        _ast(
            {
                "kind": "eligibility",
                "condition": _comparison(operator="matches_regex", value=".*"),
            }
        )
    )


def test_unknown_schema_version_is_not_coerced():
    configuration = _ast(_valid_rules()[0])
    configuration["schema_version"] = "policy-rule-ast/2.0"

    assert "UNSUPPORTED_SCHEMA_VERSION" in _error_codes(configuration)


def test_unknown_fact_field_is_rejected():
    assert "UNREGISTERED_FACT_FIELD" in _error_codes(
        _ast(
            {
                "kind": "eligibility",
                "condition": _comparison("claim.requester_name", "equals", "Person"),
            }
        )
    )


def test_unexpected_property_is_rejected():
    configuration = _ast(_valid_rules()[0])
    configuration["rule"]["script"] = "anything"

    assert "UNEXPECTED_PROPERTY" in _error_codes(configuration)


def test_missing_required_property_is_rejected():
    assert "MISSING_PROPERTY" in _error_codes(
        _ast({"kind": "eligibility"})
    )


def test_invalid_condition_value_type_is_rejected():
    assert "INVALID_TYPE" in _error_codes(
        _ast(
            {
                "kind": "eligibility",
                "condition": _comparison("claim.category", "equals", 7),  # type: ignore[arg-type]
            }
        )
    )


@pytest.mark.parametrize("value", [10.0, float("inf")])
def test_float_monetary_values_are_rejected(value):
    configuration = _ast(_valid_rules()[2])
    configuration["rule"]["limit"] = value

    assert "FLOAT_MONETARY_VALUE" in _error_codes(configuration)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "1e2", "not-a-decimal"])
def test_invalid_decimal_strings_are_rejected(value):
    configuration = _ast(_valid_rules()[2])
    configuration["rule"]["limit"] = value

    assert "INVALID_DECIMAL" in _error_codes(configuration)


def test_unsupported_currency_is_rejected():
    configuration = _ast(_valid_rules()[2])
    configuration["rule"]["currency"] = "ZZZ"

    assert "UNSUPPORTED_CURRENCY" in _error_codes(configuration)


def test_all_registered_currency_codes_are_accepted():
    result = validate_rule_configuration(
        _ast({"kind": "currency_restriction", "allowed": list(CURRENCY_SCALES)})
    )

    assert result.status is RuleValidationStatus.VALID
    assert set(CURRENCY_SCALES) == {
        "USD", "EUR", "GBP", "INR", "CAD", "AUD", "NZD", "CHF", "CNY", "JPY"
    }


def test_rule_limit_precision_uses_selected_currency_scale():
    configuration = _ast(_valid_rules()[2])
    configuration["rule"]["currency"] = "JPY"
    configuration["rule"]["limit"] = "1.00"

    assert "UNSUPPORTED_PRECISION" in _error_codes(configuration)


def test_monetary_condition_without_currency_does_not_infer_precision():
    result = validate_rule_configuration(
        _ast(
            {
                "kind": "eligibility",
                "condition": _comparison("claim.amount", "equals", "1.001"),
            }
        )
    )

    assert result.status is RuleValidationStatus.VALID
    assert {issue.code for issue in result.warnings} == {
        "MONETARY_CONDITION_CURRENCY_CONTEXT_REQUIRED"
    }


@pytest.mark.parametrize("date_value", ["2026-02-30", "2026-2-03", "03/02/2026"])
def test_invalid_iso_dates_are_rejected(date_value):
    assert "INVALID_DATE" in _error_codes(
        _ast(
            {
                "kind": "eligibility",
                "condition": _comparison("claim.expense_date", "equals", date_value),
            }
        )
    )


def test_invalid_effective_date_range_is_rejected():
    configuration = _ast(_valid_rules()[-1])
    configuration["rule"]["from"] = "2026-01-02"
    configuration["rule"]["through"] = "2026-01-01"

    assert "INVALID_DATE_RANGE" in _error_codes(configuration)


def test_required_evidence_rejects_unregistered_document_types():
    configuration = _ast(_valid_rules()[7])
    configuration["rule"]["document_type"] = "supporting_spreadsheet"

    assert "UNSUPPORTED_DOCUMENT_TYPE" in _error_codes(configuration)


def test_empty_aggregates_are_rejected():
    assert "EMPTY_AGGREGATE" in _error_codes(
        _ast(
            {
                "kind": "eligibility",
                "condition": {"kind": "all", "conditions": []},
            }
        )
    )


def test_condition_depth_limit_and_boundary():
    leaf = _comparison()
    at_limit = leaf
    for _ in range(MAX_CONDITION_DEPTH - 1):
        at_limit = {"kind": "all", "conditions": [at_limit]}
    assert validate_rule_configuration(
        _ast({"kind": "eligibility", "condition": at_limit})
    ).status is RuleValidationStatus.VALID

    too_deep = {"kind": "all", "conditions": [at_limit]}
    assert "CONDITION_DEPTH_EXCEEDED" in _error_codes(
        _ast({"kind": "eligibility", "condition": too_deep})
    )


def _condition_tree_with_node_count(total_nodes: int) -> dict:
    remaining = total_nodes - 1
    branches = []
    while remaining > 0:
        leaf_count = min(MAX_ARRAY_CARDINALITY, remaining - 1)
        if leaf_count < 1:
            branches.append(_comparison())
            remaining -= 1
        else:
            branches.append(
                {"kind": "all", "conditions": [_comparison() for _ in range(leaf_count)]}
            )
            remaining -= leaf_count + 1
    return {"kind": "all", "conditions": branches}


def test_condition_node_limit_and_boundary():
    assert validate_rule_configuration(
        _ast(
            {
                "kind": "eligibility",
                "condition": _condition_tree_with_node_count(MAX_CONDITION_NODES),
            }
        )
    ).status is RuleValidationStatus.VALID
    assert "CONDITION_NODE_LIMIT_EXCEEDED" in _error_codes(
        _ast(
            {
                "kind": "eligibility",
                "condition": _condition_tree_with_node_count(MAX_CONDITION_NODES + 1),
            }
        )
    )


def test_array_cardinality_limit_and_boundary():
    values = [str(index) for index in range(MAX_ARRAY_CARDINALITY)]
    valid = _ast(
        {
            "kind": "eligibility",
            "condition": _comparison("claim.category", "in", values),
        }
    )
    assert validate_rule_configuration(valid).status is RuleValidationStatus.VALID

    too_many = deepcopy(valid)
    too_many["rule"]["condition"]["value"].append("extra")
    assert "ARRAY_CARDINALITY_EXCEEDED" in _error_codes(too_many)


def test_legacy_configuration_is_explicitly_unsupported():
    result = validate_rule_configuration({"limit_amount": 100.0, "currency": "USD"})

    assert result.status is RuleValidationStatus.UNSUPPORTED_LEGACY
    assert {issue.code for issue in result.errors} == {"LEGACY_RULE_CONFIGURATION"}
    assert result.ast is None


def test_legacy_configuration_cannot_be_parsed_as_canonical_ast():
    with pytest.raises(RuleAstValidationError) as error:
        parse_rule_ast({"limit_amount": 100.0, "currency": "USD"})

    assert error.value.code == "LEGACY_RULE_CONFIGURATION"


def test_valid_configuration_parses_consistently():
    configuration = _ast(
        _valid_rules()[0],
        applicability=_comparison("claim.category", "equals", "Travel"),
    )

    assert parse_rule_ast(configuration) == parse_rule_ast(deepcopy(configuration))


def test_decimal_validation_returns_decimal_without_float_conversion():
    parsed = validate_decimal_value("100.00", currency="USD")
    result = validate_rule_configuration(_ast(_valid_rules()[2]))

    assert result.status is RuleValidationStatus.VALID
    assert result.ast.rule.limit == "100.00"
    assert parsed == Decimal("100.00")
