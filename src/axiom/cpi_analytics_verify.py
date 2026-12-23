"""Publisher source replay, receipt verification, and independent Decimal arithmetic verification."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import gzip
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from src.axiom.analytical_contracts import Receipt, ReceiptKind
from src.discovery.fixtures import ROOT


RawLoader = Callable[[str, str], dict[str, Any]]
LOCATOR_VERSION = "1"


def _default_raw_loader(raw_path: str, expected_sha256: str) -> dict[str, Any]:
    """Load and SHA-256 verify a captured MoSPI CPI raw JSON/JSON.gz page (matching checked_bytes)."""
    rel = Path("data/raw") / raw_path
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"Unsafe raw_path: {raw_path!r}")
    raw_root = (ROOT / "data/raw").resolve()
    full = (ROOT / rel).resolve()
    if not full.is_relative_to(raw_root):
        raise ValueError("Captured raw source resolves outside the configured raw root.")
    if not full.is_file():
        raise FileNotFoundError(f"Missing captured raw source: {rel}")
    payload = full.read_bytes()
    if full.suffix == ".gz":
        payload = gzip.decompress(payload)
    actual_sha = sha256(payload).hexdigest()
    if actual_sha != expected_sha256:
        raise ValueError(f"SHA-256 mismatch for {rel}: expected {expected_sha256}, got {actual_sha}")
    return json.loads(payload.decode("utf-8"))


@dataclass(frozen=True)
class ReplayOutcome:
    verified: bool
    verification_label: str
    reason: str | None = None


class SourceReplayAdapter:
    """Replays every contributing CPI observation, weight, and imputation flag against raw source pages."""

    def __init__(self, *, raw_loader: RawLoader | None = None):
        self._raw_loader = raw_loader or _default_raw_loader
        self._page_cache: dict[tuple[str, str], dict[str, Any]] = {}

    def verify_observation(self, row: Mapping[str, Any], *, check_weight: bool = True) -> ReplayOutcome:
        raw_path = row["raw_path"]
        expected_sha = row["source_sha256"]
        try:
            cache_key = (raw_path, expected_sha)
            if cache_key not in self._page_cache:
                self._page_cache[cache_key] = self._raw_loader(raw_path, expected_sha)
            page = self._page_cache[cache_key]
            records = page["data"]
            source_row = int(row["source_row"])
            if source_row < 1 or source_row > len(records):
                return ReplayOutcome(False, "source_replay_failed", f"Row {source_row} out of bounds in {raw_path}.")
            raw = records[source_row - 1]
        except Exception as error:
            return ReplayOutcome(False, "source_replay_failed", f"{type(error).__name__}: {error}")

        raw_code = raw.get("code") or "GENERAL"
        raw_period = f"{raw['year']}-{int(raw['month_code']):02d}"
        if (
            raw.get("state") != row["geography"]
            or raw.get("sector") != row["sector"]
            or raw_code != row["category_code"]
            or raw.get("series") != row["series"]
            or int(raw["base_year"]) != int(row["base_year"])
            or raw_period != row["period"]
        ):
            return ReplayOutcome(False, "source_replay_failed", f"API row dimensions differ for {raw_path}#{source_row}.")

        if check_weight:
            raw_w = raw.get("weight")
            row_w = row.get("weight_text")
            if (None if raw_w is None else str(raw_w)) != (None if row_w is None else str(row_w)):
                return ReplayOutcome(False, "source_replay_failed", f"Weight mismatch for {raw_path}#{source_row}.")

        # Audit imputation flag strictly: None != 'N' != 'Y'.
        if raw.get("imputation") != row.get("imputation"):
            return ReplayOutcome(
                False,
                "source_replay_failed",
                f"Imputation flag mismatch for {raw_path}#{source_row}: raw={raw.get('imputation')!r}, db={row.get('imputation')!r}.",
            )

        for raw_key, centi_field in (("index", "index_centi"), ("inflation", "yoy_centi")):
            raw_val = raw.get(raw_key)
            raw_centi = None if raw_val is None or raw_val == "" else int((Decimal(str(raw_val)) * 100).to_integral_exact())
            if raw_centi != row[centi_field]:
                return ReplayOutcome(False, "source_replay_failed", f"Value mismatch ({raw_key}) for {raw_path}#{source_row}.")

        return ReplayOutcome(True, "publisher_source_replayed")


def make_observation_receipt(
    row: Mapping[str, Any],
    outcome: ReplayOutcome,
    *,
    kind: ReceiptKind = ReceiptKind.OBSERVATION,
    weight_basis: str | None = None,
) -> Receipt:
    locator: dict[str, Any] = {
        "locator_version": LOCATOR_VERSION,
        "raw_path": row["raw_path"],
        "source_row": int(row["source_row"]),
        "period": row["period"],
        "geography": row["geography"],
        "sector": row["sector"],
        "code": row["category_code"],
        "series": row["series"],
        "base_year": int(row["base_year"]),
        "index_centi": row["index_centi"],
        "yoy_centi": row["yoy_centi"],
        "weight_text": row.get("weight_text"),
        "imputation": row.get("imputation"),
    }
    if kind == ReceiptKind.WEIGHT and weight_basis is not None:
        locator["weight_basis"] = weight_basis
    return Receipt(
        id=f"obs:{row['observation_id']}:{kind.value}",
        kind=kind,
        source_uri=row["request_url"],
        capture=f"base:{row['base_year']}:{row['series']}",
        sha256=row["source_sha256"],
        locator=locator,
        retrieved_at=row["retrieved_at"],
        verification=outcome.verification_label,
        input_receipt_ids=(),
        formula=None,
    )


class ReceiptVerifier:
    """Trusted, independent receipt verifier that never trusts self-reported verification labels."""

    def __init__(self, *, replay_adapter: SourceReplayAdapter | None = None):
        self.replay = replay_adapter or SourceReplayAdapter()

    def verify(self, receipt: Receipt) -> ReplayOutcome:
        if not isinstance(receipt, Receipt):
            return ReplayOutcome(False, "receipt_invalid", "Expected a Receipt instance.")
        if receipt.kind in {ReceiptKind.OBSERVATION, ReceiptKind.WEIGHT}:
            loc = receipt.locator
            required = {
                "locator_version", "raw_path", "source_row", "period", "geography",
                "sector", "code", "series", "base_year", "index_centi", "yoy_centi",
                "weight_text", "imputation",
            }
            if not isinstance(loc, dict) or not required <= set(loc):
                return ReplayOutcome(False, "receipt_invalid", "Missing versioned locator fields for observation/weight receipt.")
            if loc.get("locator_version") != LOCATOR_VERSION:
                return ReplayOutcome(False, "receipt_invalid", f"Unsupported locator_version: {loc.get('locator_version')!r}.")
            if not receipt.sha256:
                return ReplayOutcome(False, "receipt_invalid", "Observation/weight receipt requires sha256.")
            row_proxy = {
                "raw_path": loc["raw_path"],
                "source_row": loc["source_row"],
                "source_sha256": receipt.sha256,
                "period": loc["period"],
                "geography": loc["geography"],
                "sector": loc["sector"],
                "category_code": loc["code"],
                "series": loc["series"],
                "base_year": loc["base_year"],
                "index_centi": loc["index_centi"],
                "yoy_centi": loc["yoy_centi"],
                "weight_text": loc["weight_text"],
                "imputation": loc["imputation"],
            }
            return self.replay.verify_observation(row_proxy, check_weight=True)
        if receipt.kind == ReceiptKind.CALCULATION:
            if not receipt.formula and not receipt.locator:
                return ReplayOutcome(False, "receipt_invalid", "Calculation receipt lacks formula and locator.")
            return ReplayOutcome(True, "calculation_receipt_well_formed")
        return ReplayOutcome(False, "receipt_unsupported", f"Unsupported receipt kind for CPI verifier: {receipt.kind.value!r}.")


def centi_to_decimal(centi: int | None) -> Decimal | None:
    if centi is None:
        return None
    return Decimal(centi) / Decimal(100)


def parse_positive_weight(weight_text: str | None) -> Decimal | None:
    if weight_text is None or not str(weight_text).strip():
        return None
    try:
        w = Decimal(str(weight_text))
    except InvalidOperation:
        return None
    if not w.is_finite() or w <= 0:
        return None
    return w


def replay_compare(left: Decimal, right: Decimal) -> Decimal:
    return left - right


def replay_weighted_index(pairs: Iterable[tuple[Decimal, Decimal]]) -> Decimal:
    """Compute sum(w * idx) / sum(w) in exact Decimal arithmetic."""
    num = Decimal(0)
    den = Decimal(0)
    for weight, index_val in pairs:
        if weight <= 0:
            raise ValueError("Weighted basket requires strictly positive weights.")
        num += weight * index_val
        den += weight
    if den <= 0:
        raise ValueError("Weighted basket denominator must be positive.")
    return num / den


def replay_weighted_yoy(curr_index: Decimal, prior_index: Decimal) -> Decimal:
    if prior_index <= 0:
        raise ValueError("Prior weighted basket index must be positive.")
    return (curr_index / prior_index - Decimal(1)) * Decimal(100)


def replay_quarter_ratio_yoy(curr_indices: Iterable[Decimal], prior_indices: Iterable[Decimal]) -> Decimal:
    curr_list = list(curr_indices)
    prior_list = list(prior_indices)
    if len(curr_list) != 3 or len(prior_list) != 3:
        raise ValueError("Quarter ratio YoY requires exactly 3 current and 3 prior-year monthly indices.")
    curr_mean = sum(curr_list, Decimal(0)) / Decimal(3)
    prior_mean = sum(prior_list, Decimal(0)) / Decimal(3)
    if prior_mean <= 0:
        raise ValueError("Prior quarter mean index must be positive.")
    return (curr_mean / prior_mean - Decimal(1)) * Decimal(100)


def replay_quarter_mean_yoy(monthly_yoy: Iterable[Decimal]) -> Decimal:
    vals = list(monthly_yoy)
    if len(vals) != 3:
        raise ValueError("Quarter mean monthly YoY requires exactly 3 monthly rates.")
    return sum(vals, Decimal(0)) / Decimal(3)
