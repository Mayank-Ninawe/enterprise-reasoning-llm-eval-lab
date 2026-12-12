from __future__ import annotations

from decimal import (
    ROUND_HALF_UP,
    Decimal,
    InvalidOperation,
    localcontext,
)
from types import MappingProxyType

from backend.app.schemas.policy_rule_ast import (
    CURRENCY_SCALE_REGISTRY_VERSION,
    CURRENCY_SCALES,
    validate_currency_code,
)
from backend.app.schemas.reasoning_results import (
    CalculationRequest,
    CalculationResult,
)

ROUNDING_MODES = MappingProxyType({code: ROUND_HALF_UP for code in CURRENCY_SCALES})


def _decimal(value: Decimal | None) -> Decimal | None:
    if value is None or not isinstance(value, Decimal) or not value.is_finite():
        return None
    return value


def _format(value: Decimal) -> str:
    return format(value, "f")


def calculate(request: CalculationRequest) -> CalculationResult:
    """Perform only the explicitly requested same-currency Decimal operation."""
    operand_values = tuple(
        (operand.operand_id, _format(operand.amount) if operand.amount is not None else None)
        for operand in request.operands
    )
    fact_ids = tuple(
        operand.fact_id for operand in request.operands if operand.fact_id is not None
    )
    try:
        validate_currency_code(request.result_currency)
        for operand in request.operands:
            validate_currency_code(operand.currency)
    except ValueError:
        return CalculationResult(
            calculation_id=request.calculation_id,
            operation=request.operation,
            status="unknown",
            currency=request.result_currency,
            currency_registry_version=CURRENCY_SCALE_REGISTRY_VERSION,
            operand_values=operand_values,
            reason_codes=("UNSUPPORTED_CURRENCY",),
            fact_ids=fact_ids,
            rule_version=request.rule_version,
        )

    scale = CURRENCY_SCALES[request.result_currency]
    rounding = ROUNDING_MODES.get(request.result_currency)
    if rounding is None:
        return CalculationResult(
            calculation_id=request.calculation_id,
            operation=request.operation,
            status="unknown",
            currency=request.result_currency,
            currency_registry_version=CURRENCY_SCALE_REGISTRY_VERSION,
            scale=scale,
            operand_values=operand_values,
            reason_codes=("ROUNDING_MODE_UNAVAILABLE",),
            fact_ids=fact_ids,
            rule_version=request.rule_version,
        )
    quantum = Decimal(1).scaleb(-scale)
    values = [_decimal(operand.amount) for operand in request.operands]
    if any(value is None for value in values):
        return CalculationResult(
            calculation_id=request.calculation_id,
            operation=request.operation,
            status="unknown",
            currency=request.result_currency,
            currency_registry_version=CURRENCY_SCALE_REGISTRY_VERSION,
            scale=scale,
            quantum=_format(quantum),
            rounding_mode="ROUND_HALF_UP",
            operand_values=operand_values,
            reason_codes=("CALCULATION_OPERAND_MISSING_OR_INVALID",),
            fact_ids=fact_ids,
            rule_version=request.rule_version,
        )
    if any(operand.currency != request.result_currency for operand in request.operands):
        return CalculationResult(
            calculation_id=request.calculation_id,
            operation=request.operation,
            status="unknown",
            currency=request.result_currency,
            currency_registry_version=CURRENCY_SCALE_REGISTRY_VERSION,
            scale=scale,
            quantum=_format(quantum),
            rounding_mode="ROUND_HALF_UP",
            operand_values=operand_values,
            reason_codes=("CURRENCY_MISMATCH_NO_CONVERSION",),
            fact_ids=fact_ids,
            rule_version=request.rule_version,
        )

    decimal_values = [value for value in values if value is not None]
    excessive_precision = any(
        max(0, -value.as_tuple().exponent) > scale for value in decimal_values
    )
    if excessive_precision and not request.rounding_authorized:
        return CalculationResult(
            calculation_id=request.calculation_id,
            operation=request.operation,
            status="unknown",
            currency=request.result_currency,
            currency_registry_version=CURRENCY_SCALE_REGISTRY_VERSION,
            scale=scale,
            quantum=_format(quantum),
            rounding_mode="ROUND_HALF_UP",
            operand_values=operand_values,
            reason_codes=("UNSUPPORTED_PRECISION",),
            fact_ids=fact_ids,
            rule_version=request.rule_version,
        )
    if request.operation == "subtract" and len(decimal_values) != 2:
        return _invalid(request, operand_values, fact_ids, "INVALID_OPERAND_COUNT")
    if request.operation == "reconcile" and len(decimal_values) < 2:
        return _invalid(request, operand_values, fact_ids, "INVALID_OPERAND_COUNT")

    try:
        with localcontext() as context:
            context.prec = max(28, sum(len(value.as_tuple().digits) for value in decimal_values) + 8)
            if request.operation in {"sum", "reconcile"}:
                unrounded = sum(decimal_values[:-1] if request.operation == "reconcile" else decimal_values, Decimal(0))
            elif request.operation == "subtract":
                unrounded = decimal_values[0] - decimal_values[1]
            elif request.operation == "minimum":
                unrounded = min(decimal_values)
            elif request.operation == "maximum":
                unrounded = max(decimal_values)
            else:
                return _invalid(request, operand_values, fact_ids, "UNSUPPORTED_CALCULATION_OPERATION")
            quantized = unrounded.quantize(quantum, rounding=rounding)
            status = "calculated"
            reasons: tuple[str, ...] = ()
            if request.operation == "reconcile":
                expected_total = decimal_values[-1].quantize(quantum, rounding=rounding)
                if quantized != expected_total:
                    status = "mismatch"
                    reasons = ("RECONCILIATION_MISMATCH",)
                else:
                    quantized = expected_total
    except (InvalidOperation, ArithmeticError):
        return _invalid(request, operand_values, fact_ids, "CALCULATION_FAILED")
    return CalculationResult(
        calculation_id=request.calculation_id,
        operation=request.operation,
        status=status,
        currency=request.result_currency,
        currency_registry_version=CURRENCY_SCALE_REGISTRY_VERSION,
        scale=scale,
        quantum=_format(quantum),
        rounding_mode="ROUND_HALF_UP",
        operand_values=operand_values,
        unrounded_result=_format(unrounded),
        quantized_result=_format(quantized),
        reason_codes=reasons,
        fact_ids=fact_ids,
        rule_version=request.rule_version,
    )


def _invalid(
    request: CalculationRequest,
    operand_values: tuple[tuple[str, str | None], ...],
    fact_ids: tuple,
    code: str,
) -> CalculationResult:
    return CalculationResult(
        calculation_id=request.calculation_id,
        operation=request.operation,
        status="invalid",
        currency=request.result_currency,
        currency_registry_version=CURRENCY_SCALE_REGISTRY_VERSION,
        operand_values=operand_values,
        reason_codes=(code,),
        fact_ids=fact_ids,
        rule_version=request.rule_version,
    )
