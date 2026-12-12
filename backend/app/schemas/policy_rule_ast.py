"""Strict, side-effect-free validation for policy-rule-ast/1.0.

Initial resource bounds: at most 8 condition levels, 64 condition nodes, and
50 items in any array. Validation checks syntax and data contracts only; it
does not execute rules or establish that unavailable fact sources exist.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum
from types import MappingProxyType
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, ValidationError

SCHEMA_VERSION = "policy-rule-ast/1.0"
CURRENCY_SCALE_REGISTRY_VERSION = "currency-scale-registry/1.0"
MAX_CONDITION_DEPTH = 8
MAX_CONDITION_NODES = 64
MAX_ARRAY_CARDINALITY = 50

CURRENCY_SCALES = MappingProxyType(
    {
        "USD": 2,
        "EUR": 2,
        "GBP": 2,
        "INR": 2,
        "CAD": 2,
        "AUD": 2,
        "NZD": 2,
        "CHF": 2,
        "CNY": 2,
        "JPY": 0,
    }
)

COMPARISON_OPERATORS = frozenset(
    {
        "equals",
        "not_equals",
        "greater_than",
        "greater_than_or_equal",
        "less_than",
        "less_than_or_equal",
        "in",
        "not_in",
    }
)
EXISTENCE_OPERATORS = frozenset({"exists", "missing"})
ALL_OPERATORS = COMPARISON_OPERATORS | EXISTENCE_OPERATORS | {"all", "any"}
_NUMERIC_OPERATORS = COMPARISON_OPERATORS
_SCALAR_NUMERIC_OPERATORS = COMPARISON_OPERATORS - {"in", "not_in"}
_CATEGORICAL_OPERATORS = frozenset({"equals", "not_equals", "in", "not_in"})
_DATE_OPERATORS = COMPARISON_OPERATORS
_CONDITION_KINDS = frozenset({"comparison", "existence", "all", "any"})
_CONDITION_RULE_KINDS = frozenset(
    {"eligibility", "exception", "approval_requirement"}
)
_SUPPORTED_DOCUMENT_TYPES = frozenset({"invoice", "receipt"})
_DECIMAL_PATTERN = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z")
_ISO_DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


@dataclass(frozen=True)
class FactFieldDefinition:
    """Availability describes source presence, not evidence verification."""

    name: str
    data_type: Literal["decimal", "date", "category", "text"]
    kind: Literal["monetary", "date", "categorical", "textual"]
    permitted_comparison_operators: frozenset[str]
    availability: Literal["implemented", "not_provided"]
    currency_field: str | None = None


def _field(
    name: str,
    data_type: Literal["decimal", "date", "category", "text"],
    kind: Literal["monetary", "date", "categorical", "textual"],
    operators: frozenset[str],
    availability: Literal["implemented", "not_provided"],
    currency_field: str | None = None,
) -> FactFieldDefinition:
    return FactFieldDefinition(
        name=name,
        data_type=data_type,
        kind=kind,
        permitted_comparison_operators=operators,
        availability=availability,
        currency_field=currency_field,
    )


_IMPLEMENTED = "implemented"
_NOT_PROVIDED = "not_provided"
FIELD_REGISTRY = MappingProxyType(
    {
        "claim.amount": _field(
            "claim.amount", "decimal", "monetary", _NUMERIC_OPERATORS, _IMPLEMENTED,
            "claim.currency",
        ),
        "claim.expense_date": _field(
            "claim.expense_date", "date", "date", _DATE_OPERATORS, _IMPLEMENTED
        ),
        "claim.category": _field(
            "claim.category", "category", "categorical", _CATEGORICAL_OPERATORS,
            _IMPLEMENTED,
        ),
        "claim.currency": _field(
            "claim.currency", "category", "categorical", _CATEGORICAL_OPERATORS,
            _IMPLEMENTED,
        ),
        "claim.merchant": _field(
            "claim.merchant", "text", "textual", _CATEGORICAL_OPERATORS, _IMPLEMENTED
        ),
        "claim.description": _field(
            "claim.description", "text", "textual", _CATEGORICAL_OPERATORS, _IMPLEMENTED
        ),
        "receipt.document_type": _field(
            "receipt.document_type", "category", "categorical", _CATEGORICAL_OPERATORS,
            _IMPLEMENTED,
        ),
        "receipt.merchant_name": _field(
            "receipt.merchant_name", "text", "textual", _CATEGORICAL_OPERATORS,
            _IMPLEMENTED,
        ),
        "receipt.transaction_date": _field(
            "receipt.transaction_date", "date", "date", _DATE_OPERATORS, _IMPLEMENTED
        ),
        "receipt.invoice_date": _field(
            "receipt.invoice_date", "date", "date", _DATE_OPERATORS, _IMPLEMENTED
        ),
        "receipt.due_date": _field(
            "receipt.due_date", "date", "date", _DATE_OPERATORS, _IMPLEMENTED
        ),
        "receipt.subtotal": _field(
            "receipt.subtotal", "decimal", "monetary", _NUMERIC_OPERATORS, _IMPLEMENTED,
            "receipt.currency",
        ),
        "receipt.tax_amount": _field(
            "receipt.tax_amount", "decimal", "monetary", _NUMERIC_OPERATORS, _IMPLEMENTED,
            "receipt.currency",
        ),
        "receipt.tip_amount": _field(
            "receipt.tip_amount", "decimal", "monetary", _NUMERIC_OPERATORS, _IMPLEMENTED,
            "receipt.currency",
        ),
        "receipt.total_amount": _field(
            "receipt.total_amount", "decimal", "monetary", _NUMERIC_OPERATORS, _IMPLEMENTED,
            "receipt.currency",
        ),
        "receipt.currency": _field(
            "receipt.currency", "category", "categorical", _CATEGORICAL_OPERATORS,
            _IMPLEMENTED,
        ),
        "employee.employee_id": _field(
            "employee.employee_id", "text", "textual", _CATEGORICAL_OPERATORS,
            _NOT_PROVIDED,
        ),
        "employee.role": _field(
            "employee.role", "category", "categorical", _CATEGORICAL_OPERATORS,
            _NOT_PROVIDED,
        ),
        "employee.grade": _field(
            "employee.grade", "category", "categorical", _CATEGORICAL_OPERATORS,
            _NOT_PROVIDED,
        ),
        "employee.geography": _field(
            "employee.geography", "category", "categorical", _CATEGORICAL_OPERATORS,
            _NOT_PROVIDED,
        ),
        "approval.record_status": _field(
            "approval.record_status", "category", "categorical", _CATEGORICAL_OPERATORS,
            _NOT_PROVIDED,
        ),
    }
)

_BoundedText = Annotated[StrictStr, Field(min_length=1, max_length=256)]
_BoundedStringArray = Annotated[
    list[_BoundedText],
    Field(min_length=1, max_length=MAX_ARRAY_CARDINALITY),
]
_ConditionValue = _BoundedText | Annotated[
    list[_BoundedText],
    Field(min_length=1, max_length=MAX_ARRAY_CARDINALITY),
]


class _AstModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


ComparisonOperator = Literal[
    "equals",
    "not_equals",
    "greater_than",
    "greater_than_or_equal",
    "less_than",
    "less_than_or_equal",
    "in",
    "not_in",
]


class ComparisonCondition(_AstModel):
    kind: Literal["comparison"]
    field: Annotated[StrictStr, Field(min_length=1, max_length=80)]
    operator: ComparisonOperator
    value: _ConditionValue


class ExistenceCondition(_AstModel):
    kind: Literal["existence"]
    field: Annotated[StrictStr, Field(min_length=1, max_length=80)]
    operator: Literal["exists", "missing"]


class AllCondition(_AstModel):
    kind: Literal["all"]
    conditions: Annotated[
        list[Condition],
        Field(min_length=1, max_length=MAX_ARRAY_CARDINALITY),
    ]


class AnyCondition(_AstModel):
    kind: Literal["any"]
    conditions: Annotated[
        list[Condition],
        Field(min_length=1, max_length=MAX_ARRAY_CARDINALITY),
    ]


Condition = Annotated[
    ComparisonCondition | ExistenceCondition | AllCondition | AnyCondition,
    Field(discriminator="kind"),
]
AllCondition.model_rebuild()
AnyCondition.model_rebuild()


class EligibilityRule(_AstModel):
    kind: Literal["eligibility"]
    condition: Condition


class CategoryRestrictionRule(_AstModel):
    kind: Literal["category_restriction"]
    allowed_categories: _BoundedStringArray


class TransactionCapRule(_AstModel):
    kind: Literal["transaction_cap"]
    amount_field: _BoundedText
    limit: _BoundedText
    currency: Annotated[StrictStr, Field(min_length=3, max_length=3)]
    operator: ComparisonOperator


class PeriodCapRule(_AstModel):
    kind: Literal["period_cap"]
    period: Literal["monthly"]
    amount_field: _BoundedText
    limit: _BoundedText
    currency: Annotated[StrictStr, Field(min_length=3, max_length=3)]
    employee_field: Literal["employee.employee_id"]


class CurrencyRestrictionRule(_AstModel):
    kind: Literal["currency_restriction"]
    allowed: _BoundedStringArray


class RoleScopeRule(_AstModel):
    kind: Literal["role_scope"]
    roles: _BoundedStringArray
    as_of_field: Literal["claim.expense_date"]


class GeographicScopeRule(_AstModel):
    kind: Literal["geographic_scope"]
    regions: _BoundedStringArray
    as_of_field: Literal["claim.expense_date"]


class RequiredEvidenceRule(_AstModel):
    kind: Literal["required_evidence"]
    document_type: _BoundedText
    minimum_count: Annotated[StrictInt, Field(ge=1, le=MAX_ARRAY_CARDINALITY)]


class ExceptionRule(_AstModel):
    kind: Literal["exception"]
    condition: Condition
    target_rule_ids: _BoundedStringArray
    effect: Literal["exclude_rule"]


class ApprovalRequirementRule(_AstModel):
    kind: Literal["approval_requirement"]
    condition: Condition
    approval_field: Literal["approval.record_status"]
    required_status: Literal["approved"]


class EffectiveDateRestrictionRule(_AstModel):
    kind: Literal["effective_date_restriction"]
    from_: Annotated[StrictStr, Field(alias="from", min_length=10, max_length=10)]
    through: Annotated[StrictStr, Field(min_length=10, max_length=10)]


Rule = Annotated[
    EligibilityRule
    | CategoryRestrictionRule
    | TransactionCapRule
    | PeriodCapRule
    | CurrencyRestrictionRule
    | RoleScopeRule
    | GeographicScopeRule
    | RequiredEvidenceRule
    | ExceptionRule
    | ApprovalRequirementRule
    | EffectiveDateRestrictionRule,
    Field(discriminator="kind"),
]


class PolicyRuleAst(_AstModel):
    schema_version: Literal["policy-rule-ast/1.0"]
    rule: Rule
    applicability: Condition | None


class RuleValidationStatus(str, Enum):
    VALID = "valid"
    INVALID = "invalid"
    UNSUPPORTED_LEGACY = "unsupported_legacy"
    UNSUPPORTED_SCHEMA = "unsupported_schema"


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    path: str
    message: str


@dataclass(frozen=True)
class RuleValidationResult:
    status: RuleValidationStatus
    ast: PolicyRuleAst | None
    errors: tuple[ValidationIssue, ...] = ()
    warnings: tuple[ValidationIssue, ...] = ()
    unavailable_fields: tuple[str, ...] = ()


class RuleAstValidationError(ValueError):
    def __init__(self, issues: tuple[ValidationIssue, ...]):
        self.issues = issues
        super().__init__("; ".join(f"{item.code} at {item.path}: {item.message}" for item in issues))

    @property
    def code(self) -> str:
        return self.issues[0].code


def validate_currency_code(value: object, *, path: str = "currency") -> str:
    if not isinstance(value, str) or value not in CURRENCY_SCALES:
        raise RuleAstValidationError(
            (
                ValidationIssue(
                    "UNSUPPORTED_CURRENCY",
                    path,
                    f"Currency must be one of the {CURRENCY_SCALE_REGISTRY_VERSION} codes.",
                ),
            )
        )
    return value


def validate_decimal_value(
    value: object,
    *,
    currency: str | None = None,
    path: str = "value",
) -> Decimal:
    if isinstance(value, float):
        raise RuleAstValidationError(
            (ValidationIssue("FLOAT_MONETARY_VALUE", path, "Use a decimal string, not a float."),)
        )
    if not isinstance(value, str):
        raise RuleAstValidationError(
            (ValidationIssue("DECIMAL_STRING_REQUIRED", path, "Financial values must be decimal strings."),)
        )
    if not _DECIMAL_PATTERN.fullmatch(value):
        raise RuleAstValidationError(
            (
                ValidationIssue(
                    "INVALID_DECIMAL",
                    path,
                    "Use a finite base-10 decimal string without exponent notation.",
                ),
            )
        )
    try:
        parsed = Decimal(value)
    except InvalidOperation as error:
        raise RuleAstValidationError(
            (ValidationIssue("INVALID_DECIMAL", path, "The decimal string is invalid."),)
        ) from error
    if not parsed.is_finite():
        raise RuleAstValidationError(
            (ValidationIssue("INVALID_DECIMAL", path, "Financial values must be finite."),)
        )
    if currency is not None:
        maximum_scale = CURRENCY_SCALES[
            validate_currency_code(currency, path=f"{path}.currency")
        ]
        scale = max(0, -parsed.as_tuple().exponent)
        if scale > maximum_scale:
            raise RuleAstValidationError(
                (
                    ValidationIssue(
                        "UNSUPPORTED_PRECISION",
                        path,
                        f"Value has {scale} decimal places; the permitted scale is {maximum_scale}.",
                    ),
                )
            )
    return parsed


def validate_field_operator_compatibility(
    field: str,
    operator: str,
    *,
    path: str = "condition",
) -> None:
    definition = FIELD_REGISTRY.get(field)
    if definition is None:
        raise RuleAstValidationError(
            (ValidationIssue("UNREGISTERED_FACT_FIELD", f"{path}.field", "Field is not registered."),)
        )
    if operator in EXISTENCE_OPERATORS:
        return
    if operator in {"all", "any"}:
        raise RuleAstValidationError(
            (
                ValidationIssue(
                    "OPERATOR_NODE_MISMATCH",
                    f"{path}.operator",
                    "Aggregate operators require an `all` or `any` condition node.",
                ),
            )
        )
    if operator not in ALL_OPERATORS:
        raise RuleAstValidationError(
            (ValidationIssue("UNKNOWN_OPERATOR", f"{path}.operator", "Operator is not supported."),)
        )
    if operator not in definition.permitted_comparison_operators:
        raise RuleAstValidationError(
            (
                ValidationIssue(
                    "OPERATOR_NOT_PERMITTED_FOR_FIELD",
                    f"{path}.operator",
                    f"Operator is not permitted for the {definition.data_type} field.",
                ),
            )
        )


def validate_rule_kind_configuration(rule: object) -> RuleValidationResult:
    """Validate a rule body without accepting legacy or alternate envelopes."""
    return validate_rule_configuration(
        {"schema_version": SCHEMA_VERSION, "rule": rule, "applicability": None}
    )


def validate_rule_configuration(configuration: object) -> RuleValidationResult:
    if not isinstance(configuration, dict):
        issue = ValidationIssue("INVALID_TYPE", "$", "Rule configuration must be an object.")
        return RuleValidationResult(RuleValidationStatus.INVALID, None, (issue,))
    if "schema_version" not in configuration:
        issue = ValidationIssue(
            "LEGACY_RULE_CONFIGURATION",
            "$.schema_version",
            "Configuration has no canonical schema version and is not executable under this contract.",
        )
        return RuleValidationResult(
            RuleValidationStatus.UNSUPPORTED_LEGACY, None, (issue,)
        )
    if configuration.get("schema_version") != SCHEMA_VERSION:
        issue = ValidationIssue(
            "UNSUPPORTED_SCHEMA_VERSION",
            "$.schema_version",
            f"Only {SCHEMA_VERSION} is supported.",
        )
        return RuleValidationResult(
            RuleValidationStatus.UNSUPPORTED_SCHEMA, None, (issue,)
        )
    try:
        _preflight(configuration)
        parsed = PolicyRuleAst.model_validate(configuration)
        semantic_issues = _validate_semantics(parsed)
        if semantic_issues:
            raise RuleAstValidationError(tuple(semantic_issues))
    except RuleAstValidationError as error:
        status = (
            RuleValidationStatus.UNSUPPORTED_SCHEMA
            if any(issue.code == "UNSUPPORTED_SCHEMA_VERSION" for issue in error.issues)
            else RuleValidationStatus.INVALID
        )
        return RuleValidationResult(status, None, error.issues)
    except ValidationError as error:
        issues = _validation_error_issues(error)
        return RuleValidationResult(RuleValidationStatus.INVALID, None, issues)

    warnings, unavailable_fields = _validation_warnings(parsed)
    return RuleValidationResult(
        RuleValidationStatus.VALID,
        parsed,
        warnings=warnings,
        unavailable_fields=unavailable_fields,
    )


def parse_rule_ast(configuration: object) -> PolicyRuleAst:
    result = validate_rule_configuration(configuration)
    if result.status is not RuleValidationStatus.VALID:
        raise RuleAstValidationError(result.errors)
    if result.ast is None:
        raise RuleAstValidationError(
            (ValidationIssue("INVALID_AST", "$", "Validated AST was not produced."),)
        )
    return result.ast


def _preflight(configuration: dict) -> None:
    _check_array_bounds(configuration)
    rule = configuration.get("rule")
    if isinstance(rule, dict):
        kind = rule.get("kind")
        known_rule_kinds = {
            "eligibility",
            "category_restriction",
            "transaction_cap",
            "period_cap",
            "currency_restriction",
            "role_scope",
            "geographic_scope",
            "required_evidence",
            "exception",
            "approval_requirement",
            "effective_date_restriction",
        }
        if isinstance(kind, str) and kind not in known_rule_kinds:
            _fail("UNKNOWN_RULE_KIND", "$.rule.kind", "Rule kind is not supported.")
        if kind in {"transaction_cap", "period_cap"} and isinstance(
            rule.get("limit"), float
        ):
            _fail(
                "FLOAT_MONETARY_VALUE",
                "$.rule.limit",
                "Use a decimal string, not a float.",
            )

    roots: list[tuple[object, str]] = []
    if configuration.get("applicability") is not None:
        roots.append((configuration["applicability"], "$.applicability"))
    if (
        isinstance(rule, dict)
        and rule.get("kind") in _CONDITION_RULE_KINDS
        and "condition" in rule
    ):
        roots.append((rule["condition"], "$.rule.condition"))

    stack = [(node, 1, path) for node, path in roots]
    node_count = 0
    while stack:
        node, depth, path = stack.pop()
        if not isinstance(node, dict):
            continue
        kind = node.get("kind")
        if kind is None:
            continue
        if kind not in _CONDITION_KINDS:
            _fail("UNKNOWN_CONDITION_KIND", f"{path}.kind", "Condition kind is not supported.")
        node_count += 1
        if depth > MAX_CONDITION_DEPTH:
            _fail(
                "CONDITION_DEPTH_EXCEEDED",
                path,
                f"Condition nesting cannot exceed {MAX_CONDITION_DEPTH} levels.",
            )
        if node_count > MAX_CONDITION_NODES:
            _fail(
                "CONDITION_NODE_LIMIT_EXCEEDED",
                path,
                f"An AST cannot contain more than {MAX_CONDITION_NODES} condition nodes.",
            )

        if kind in {"comparison", "existence"}:
            operator = node.get("operator")
            if isinstance(operator, str):
                if operator not in ALL_OPERATORS:
                    _fail(
                        "UNKNOWN_OPERATOR",
                        f"{path}.operator",
                        "Operator is not supported.",
                    )
                permitted = (
                    COMPARISON_OPERATORS if kind == "comparison" else EXISTENCE_OPERATORS
                )
                if operator not in permitted:
                    _fail(
                        "OPERATOR_NODE_MISMATCH",
                        f"{path}.operator",
                        f"Operator is not valid for a {kind} condition.",
                    )
            field_name = node.get("field")
            definition = FIELD_REGISTRY.get(field_name) if isinstance(field_name, str) else None
            value = node.get("value")
            if (
                kind == "comparison"
                and definition is not None
                and definition.kind == "monetary"
                and _contains_float(value)
            ):
                _fail(
                    "FLOAT_MONETARY_VALUE",
                    f"{path}.value",
                    "Use decimal strings, not floats.",
                )
        elif kind in {"all", "any"}:
            conditions = node.get("conditions")
            if conditions == []:
                _fail(
                    "EMPTY_AGGREGATE",
                    f"{path}.conditions",
                    "Condition aggregates must contain at least one child.",
                )
            if isinstance(conditions, list):
                for index in range(len(conditions) - 1, -1, -1):
                    stack.append((conditions[index], depth + 1, f"{path}.conditions[{index}]"))


def _check_array_bounds(value: object) -> None:
    stack = [(value, "$")]
    visited: set[int] = set()
    while stack:
        current, path = stack.pop()
        if isinstance(current, dict):
            identity = id(current)
            if identity in visited:
                continue
            visited.add(identity)
            stack.extend((child, f"{path}.{key}") for key, child in current.items())
        elif isinstance(current, list):
            if len(current) > MAX_ARRAY_CARDINALITY:
                _fail(
                    "ARRAY_CARDINALITY_EXCEEDED",
                    path,
                    f"Arrays cannot contain more than {MAX_ARRAY_CARDINALITY} items.",
                )
            identity = id(current)
            if identity in visited:
                continue
            visited.add(identity)
            stack.extend((child, f"{path}[{index}]") for index, child in enumerate(current))


def _contains_float(value: object) -> bool:
    if isinstance(value, float):
        return True
    return isinstance(value, list) and any(isinstance(item, float) for item in value)


def _validate_semantics(ast: PolicyRuleAst) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for root, path in _condition_roots(ast):
        stack = [(root, path)]
        while stack:
            node, node_path = stack.pop()
            if isinstance(node, (AllCondition, AnyCondition)):
                stack.extend(
                    (child, f"{node_path}.conditions[{index}]")
                    for index, child in reversed(list(enumerate(node.conditions)))
                )
                continue
            field_name = node.field
            try:
                validate_field_operator_compatibility(
                    field_name, node.operator, path=node_path
                )
            except RuleAstValidationError as error:
                issues.extend(error.issues)
                continue
            definition = FIELD_REGISTRY.get(field_name)
            if definition is None:
                continue
            if isinstance(node, ComparisonCondition):
                is_array = isinstance(node.value, list)
                if (node.operator in {"in", "not_in"}) != is_array:
                    issues.append(
                        ValidationIssue(
                            "OPERATOR_VALUE_SHAPE",
                            f"{node_path}.value",
                            "`in` and `not_in` require a non-empty array; other operators require one scalar.",
                        )
                    )
                    continue
                values = node.value if is_array else [node.value]
                for index, item in enumerate(values):
                    item_path = f"{node_path}.value[{index}]" if is_array else f"{node_path}.value"
                    issues.extend(_validate_field_value(definition, item, item_path))
    issues.extend(_validate_rule(ast.rule))
    return issues


def _condition_roots(ast: PolicyRuleAst) -> list[tuple[Condition, str]]:
    roots: list[tuple[Condition, str]] = []
    if ast.applicability is not None:
        roots.append((ast.applicability, "$.applicability"))
    if isinstance(
        ast.rule,
        (EligibilityRule, ExceptionRule, ApprovalRequirementRule),
    ):
        roots.append((ast.rule.condition, "$.rule.condition"))
    return roots


def _validate_field_value(
    definition: FactFieldDefinition, value: str, path: str
) -> list[ValidationIssue]:
    if definition.data_type == "decimal":
        try:
            validate_decimal_value(value, path=path)
        except RuleAstValidationError as error:
            return list(error.issues)
    elif definition.data_type == "date":
        try:
            _parse_iso_date(value, path)
        except RuleAstValidationError as error:
            return list(error.issues)
    elif definition.name in {"claim.currency", "receipt.currency"}:
        try:
            validate_currency_code(value, path=path)
        except RuleAstValidationError as error:
            return list(error.issues)
    return []


def _validate_rule(rule: Rule) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    if isinstance(rule, (TransactionCapRule, PeriodCapRule)):
        definition = FIELD_REGISTRY.get(rule.amount_field)
        if definition is None:
            issues.append(
                ValidationIssue(
                    "UNREGISTERED_FACT_FIELD",
                    "$.rule.amount_field",
                    "Amount field is not registered.",
                )
            )
        elif definition.kind != "monetary":
            issues.append(
                ValidationIssue(
                    "INVALID_MONETARY_FIELD",
                    "$.rule.amount_field",
                    "Amount field must be registered as monetary.",
                )
            )
        currency = None
        try:
            currency = validate_currency_code(rule.currency, path="$.rule.currency")
        except RuleAstValidationError as error:
            issues.extend(error.issues)
        if currency is not None:
            try:
                validate_decimal_value(
                    rule.limit, currency=currency, path="$.rule.limit"
                )
            except RuleAstValidationError as error:
                issues.extend(error.issues)
        if (
            isinstance(rule, TransactionCapRule)
            and rule.operator not in _SCALAR_NUMERIC_OPERATORS
        ):
            issues.append(
                ValidationIssue(
                    "OPERATOR_NOT_PERMITTED_FOR_FIELD",
                    "$.rule.operator",
                    "Transaction-cap operators must be scalar numeric comparisons.",
                )
            )
    elif isinstance(rule, CurrencyRestrictionRule):
        for index, currency in enumerate(rule.allowed):
            try:
                validate_currency_code(currency, path=f"$.rule.allowed[{index}]")
            except RuleAstValidationError as error:
                issues.extend(error.issues)
    elif isinstance(rule, RequiredEvidenceRule):
        if rule.document_type not in _SUPPORTED_DOCUMENT_TYPES:
            issues.append(
                ValidationIssue(
                    "UNSUPPORTED_DOCUMENT_TYPE",
                    "$.rule.document_type",
                    "Document type is not in the supported extraction registry.",
                )
            )
    elif isinstance(rule, EffectiveDateRestrictionRule):
        start = _parse_iso_date(rule.from_, "$.rule.from")
        end = _parse_iso_date(rule.through, "$.rule.through")
        if start is not None and end is not None and end < start:
            issues.append(
                ValidationIssue(
                    "INVALID_DATE_RANGE",
                    "$.rule",
                    "`through` must be on or after `from`.",
                )
            )
    return issues


def _parse_iso_date(value: str, path: str) -> date | None:
    if not _ISO_DATE_PATTERN.fullmatch(value):
        raise RuleAstValidationError(
            (
                ValidationIssue(
                    "INVALID_DATE",
                    path,
                    "Date must use the ISO calendar format YYYY-MM-DD.",
                ),
            )
        )
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise RuleAstValidationError(
            (ValidationIssue("INVALID_DATE", path, "Date is not a valid calendar date."),)
        ) from error
    return parsed


def _availability_warnings(
    ast: PolicyRuleAst,
) -> tuple[tuple[ValidationIssue, ...], tuple[str, ...]]:
    unavailable: set[str] = set()
    paths: dict[str, str] = {}
    for root, path in _condition_roots(ast):
        stack = [(root, path)]
        while stack:
            node, node_path = stack.pop()
            if isinstance(node, (AllCondition, AnyCondition)):
                stack.extend(
                    (child, f"{node_path}.conditions[{index}]")
                    for index, child in reversed(list(enumerate(node.conditions)))
                )
            else:
                definition = FIELD_REGISTRY[node.field]
                if definition.availability == _NOT_PROVIDED:
                    unavailable.add(definition.name)
                    paths[definition.name] = f"{node_path}.field"

    if isinstance(ast.rule, PeriodCapRule):
        unavailable.add("employee.employee_id")
        paths["employee.employee_id"] = "$.rule.employee_field"
    elif isinstance(ast.rule, RoleScopeRule):
        unavailable.update({"employee.role", "employee.grade"})
        paths["employee.role"] = "$.rule.roles"
        paths["employee.grade"] = "$.rule.roles"
    elif isinstance(ast.rule, GeographicScopeRule):
        unavailable.add("employee.geography")
        paths["employee.geography"] = "$.rule.regions"
    elif isinstance(ast.rule, ApprovalRequirementRule):
        unavailable.add("approval.record_status")
        paths["approval.record_status"] = "$.rule.approval_field"

    sorted_unavailable = tuple(sorted(unavailable))
    warnings = tuple(
        ValidationIssue(
            "AUTHORITATIVE_FIELD_NOT_PROVIDED",
            paths[name],
            f"{name} is registered for schema validation but has no authoritative application data source.",
        )
        for name in sorted_unavailable
    )
    return warnings, sorted_unavailable


def _validation_warnings(
    ast: PolicyRuleAst,
) -> tuple[tuple[ValidationIssue, ...], tuple[str, ...]]:
    availability_warnings, unavailable_fields = _availability_warnings(ast)
    monetary_warnings: list[ValidationIssue] = []
    for root, path in _condition_roots(ast):
        stack = [(root, path)]
        while stack:
            node, node_path = stack.pop()
            if isinstance(node, (AllCondition, AnyCondition)):
                stack.extend(
                    (child, f"{node_path}.conditions[{index}]")
                    for index, child in reversed(list(enumerate(node.conditions)))
                )
            elif isinstance(node, ComparisonCondition):
                definition = FIELD_REGISTRY[node.field]
                if definition.kind == "monetary" and definition.currency_field:
                    monetary_warnings.append(
                        ValidationIssue(
                            "MONETARY_CONDITION_CURRENCY_CONTEXT_REQUIRED",
                            f"{node_path}.value",
                            f"A monetary comparison requires a verified currency value from {definition.currency_field}; precision cannot be assessed without it.",
                        )
                    )
    return (*availability_warnings, *monetary_warnings), unavailable_fields


def _validation_error_issues(error: ValidationError) -> tuple[ValidationIssue, ...]:
    issues: list[ValidationIssue] = []
    for item in error.errors(include_url=False):
        location = item.get("loc", ())
        path = "$" + "".join(
            f"[{part}]" if isinstance(part, int) else f".{part}"
            for part in location
        )
        error_type = item.get("type", "")
        if error_type == "extra_forbidden":
            code, message = "UNEXPECTED_PROPERTY", "Property is not allowed by the schema."
        elif error_type == "missing":
            code, message = "MISSING_PROPERTY", "Required property is missing."
        elif error_type in {"too_long", "list_too_long"}:
            code, message = (
                "ARRAY_CARDINALITY_EXCEEDED",
                f"Array cannot contain more than {MAX_ARRAY_CARDINALITY} items.",
            )
        elif error_type in {"too_short", "list_too_short"}:
            code, message = "EMPTY_AGGREGATE", "Array must contain at least one item."
        elif error_type in {"union_tag_invalid", "union_tag_not_found"}:
            code, message = (
                ("MISSING_PROPERTY", "A `kind` discriminator is required.")
                if error_type == "union_tag_not_found"
                else ("INVALID_DISCRIMINATOR", "A supported `kind` discriminator is required.")
            )
        else:
            code, message = "INVALID_TYPE", "Value does not match the strict schema type."
        issues.append(ValidationIssue(code, path, message))
    return tuple(issues)


def _fail(code: str, path: str, message: str) -> None:
    raise RuleAstValidationError((ValidationIssue(code, path, message),))
