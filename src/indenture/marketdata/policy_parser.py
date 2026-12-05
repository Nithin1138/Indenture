"""Strict dictionary serializer and parser for MarketQualityPolicy objects."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from indenture.domain.decimals import canonical_decimal_str, parse_strict_decimal
from indenture.domain.enums import MarketDataType
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.marketdata.models import DataTypeRulePolicy, MarketQualityPolicy

_REQUIRED_POLICY_KEYS = frozenset(
    {
        "policy_id",
        "policy_version",
        "instrument_profile",
        "rules_by_type",
        "max_clock_skew_seconds",
        "require_policy_metadata_match",
        "allow_exact_duplicate_dedup",
        "allow_warn_outcomes",
    }
)
_REQUIRED_RULE_KEYS = frozenset(
    {
        "warn_max_age_seconds",
        "reject_max_age_seconds",
        "allowed_units",
        "warn_min_value",
        "warn_max_value",
        "reject_min_value",
        "reject_max_value",
        "max_abs_deviation_from_peer_median",
    }
)


def _req_str(mapping: Mapping[str, object], key: str, path: str) -> str:
    val = mapping[key]
    if not isinstance(val, str) or not val.strip():
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=path,
                    message=f"Field '{path}' must be a non-empty string.",
                    remediation=f"Supply an explicit non-empty string for {path}.",
                )
            ]
        )
    return val.strip()


def _req_bool(mapping: Mapping[str, object], key: str, path: str) -> bool:
    val = mapping[key]
    if not isinstance(val, bool):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=path,
                    message=f"Field '{path}' must be a strict boolean.",
                    remediation=f"Supply JSON true or false for {path}.",
                )
            ]
        )
    return val


def _req_int(mapping: Mapping[str, object], key: str, path: str) -> int:
    val = mapping[key]
    if isinstance(val, bool) or not isinstance(val, int):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=path,
                    message=f"Field '{path}' must be a strict integer.",
                    remediation=f"Supply an integer value for {path}.",
                )
            ]
        )
    return val


def _opt_decimal(val: object, path: str) -> Decimal | None:
    if val is None:
        return None
    if isinstance(val, bool) or not isinstance(val, (str, int)):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=path,
                    message=f"Expected strict string or integer Decimal for '{path}'.",
                    remediation="Encode numeric policy bounds as JSON strings (no floats).",
                )
            ]
        )
    return parse_strict_decimal(val, field_path=path)


def parse_quality_policy_mapping(raw: Mapping[str, object]) -> MarketQualityPolicy:
    """Parse an explicit MarketQualityPolicy mapping with zero hidden defaults."""
    missing_top = sorted(_REQUIRED_POLICY_KEYS - set(raw.keys()))
    extra_top = sorted(set(raw.keys()) - _REQUIRED_POLICY_KEYS)
    if missing_top or extra_top:
        raise IndentureError(
            [
                ErrorDetail(
                    code=(
                        ErrorCode.MISSING_REQUIRED_TERM
                        if missing_top
                        else ErrorCode.INVALID_INPUT_TYPE
                    ),
                    field_path="policy",
                    message=(
                        f"MarketQualityPolicy keys must match schema cleanly "
                        f"(missing={missing_top}, extra={extra_top})."
                    ),
                    remediation="Supply all explicit MarketQualityPolicy fields with no extras.",
                )
            ]
        )

    rules_raw = raw["rules_by_type"]
    if not isinstance(rules_raw, Mapping) or not rules_raw:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path="policy.rules_by_type",
                    message="MarketQualityPolicy JSON must define non-empty 'rules_by_type'.",
                    remediation="Define rules keyed by MarketDataType (e.g. YIELD, CLEAN_PRICE).",
                )
            ]
        )

    rules: dict[MarketDataType, DataTypeRulePolicy] = {}
    for dtype_str, rule_obj in rules_raw.items():
        if not isinstance(dtype_str, str):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="policy.rules_by_type",
                        message="rules_by_type keys must be MarketDataType strings.",
                        remediation="Use YIELD, CLEAN_PRICE, DIRTY_PRICE, or DISCOUNT_FACTOR.",
                    )
                ]
            )
        try:
            dtype = MarketDataType(dtype_str)
        except ValueError as exc:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="policy.rules_by_type",
                        message=f"Unsupported MarketDataType {dtype_str!r}.",
                        remediation="Use YIELD, CLEAN_PRICE, DIRTY_PRICE, or DISCOUNT_FACTOR.",
                    )
                ]
            ) from exc
        if not isinstance(rule_obj, Mapping):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=f"policy.rules_by_type.{dtype_str}",
                        message="Rule entry must be a JSON object.",
                        remediation="Supply explicit staleness and unit rule fields.",
                    )
                ]
            )
        missing_rule = sorted(_REQUIRED_RULE_KEYS - set(rule_obj.keys()))
        extra_rule = sorted(set(rule_obj.keys()) - _REQUIRED_RULE_KEYS)
        if missing_rule or extra_rule:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=(
                            ErrorCode.MISSING_REQUIRED_TERM
                            if missing_rule
                            else ErrorCode.INVALID_INPUT_TYPE
                        ),
                        field_path=f"policy.rules_by_type.{dtype_str}",
                        message=(
                            f"Rule keys for {dtype_str} must match schema cleanly "
                            f"(missing={missing_rule}, extra={extra_rule})."
                        ),
                        remediation=(
                            "Specify all rule fields explicitly (use null for unset bounds)."
                        ),
                    )
                ]
            )
        units_raw = rule_obj["allowed_units"]
        if not isinstance(units_raw, list) or not all(isinstance(u, str) for u in units_raw):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=f"policy.rules_by_type.{dtype_str}.allowed_units",
                        message="allowed_units must be a list of non-empty unit strings.",
                        remediation="Provide explicit unit strings.",
                    )
                ]
            )
        rules[dtype] = DataTypeRulePolicy(
            warn_max_age_seconds=_req_int(
                rule_obj,
                "warn_max_age_seconds",
                f"policy.rules_by_type.{dtype_str}.warn_max_age_seconds",
            ),
            reject_max_age_seconds=_req_int(
                rule_obj,
                "reject_max_age_seconds",
                f"policy.rules_by_type.{dtype_str}.reject_max_age_seconds",
            ),
            allowed_units=frozenset(units_raw),
            warn_min_value=_opt_decimal(
                rule_obj["warn_min_value"],
                f"policy.rules_by_type.{dtype_str}.warn_min_value",
            ),
            warn_max_value=_opt_decimal(
                rule_obj["warn_max_value"],
                f"policy.rules_by_type.{dtype_str}.warn_max_value",
            ),
            reject_min_value=_opt_decimal(
                rule_obj["reject_min_value"],
                f"policy.rules_by_type.{dtype_str}.reject_min_value",
            ),
            reject_max_value=_opt_decimal(
                rule_obj["reject_max_value"],
                f"policy.rules_by_type.{dtype_str}.reject_max_value",
            ),
            max_abs_deviation_from_peer_median=_opt_decimal(
                rule_obj["max_abs_deviation_from_peer_median"],
                f"policy.rules_by_type.{dtype_str}.max_abs_deviation_from_peer_median",
            ),
        )

    return MarketQualityPolicy(
        policy_id=_req_str(raw, "policy_id", "policy.policy_id"),
        policy_version=_req_str(raw, "policy_version", "policy.policy_version"),
        instrument_profile=_req_str(raw, "instrument_profile", "policy.instrument_profile"),
        rules_by_type=rules,
        max_clock_skew_seconds=_req_int(
            raw, "max_clock_skew_seconds", "policy.max_clock_skew_seconds"
        ),
        require_policy_metadata_match=_req_bool(
            raw, "require_policy_metadata_match", "policy.require_policy_metadata_match"
        ),
        allow_exact_duplicate_dedup=_req_bool(
            raw, "allow_exact_duplicate_dedup", "policy.allow_exact_duplicate_dedup"
        ),
        allow_warn_outcomes=_req_bool(raw, "allow_warn_outcomes", "policy.allow_warn_outcomes"),
    )


def market_quality_policy_to_dict(policy: MarketQualityPolicy) -> dict[str, object]:
    """Serialize MarketQualityPolicy to plain JSON-compatible primitives (pickle-safe)."""
    rules_dict: dict[str, object] = {}
    for dtype, rule in sorted(policy.rules_by_type.items(), key=lambda pair: pair[0].value):
        rules_dict[dtype.value] = {
            "warn_max_age_seconds": rule.warn_max_age_seconds,
            "reject_max_age_seconds": rule.reject_max_age_seconds,
            "allowed_units": sorted(rule.allowed_units),
            "warn_min_value": (
                canonical_decimal_str(rule.warn_min_value)
                if rule.warn_min_value is not None
                else None
            ),
            "warn_max_value": (
                canonical_decimal_str(rule.warn_max_value)
                if rule.warn_max_value is not None
                else None
            ),
            "reject_min_value": (
                canonical_decimal_str(rule.reject_min_value)
                if rule.reject_min_value is not None
                else None
            ),
            "reject_max_value": (
                canonical_decimal_str(rule.reject_max_value)
                if rule.reject_max_value is not None
                else None
            ),
            "max_abs_deviation_from_peer_median": (
                canonical_decimal_str(rule.max_abs_deviation_from_peer_median)
                if rule.max_abs_deviation_from_peer_median is not None
                else None
            ),
        }
    return {
        "policy_id": policy.policy_id,
        "policy_version": policy.policy_version,
        "instrument_profile": policy.instrument_profile,
        "rules_by_type": rules_dict,
        "max_clock_skew_seconds": policy.max_clock_skew_seconds,
        "require_policy_metadata_match": policy.require_policy_metadata_match,
        "allow_exact_duplicate_dedup": policy.allow_exact_duplicate_dedup,
        "allow_warn_outcomes": policy.allow_warn_outcomes,
    }
