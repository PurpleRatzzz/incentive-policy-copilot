"""Display-only currency conversion. Deterministic code; never used for eligibility or amounts."""
from __future__ import annotations

import json
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@lru_cache
def load_rates() -> dict:
    return json.loads((ROOT / "config" / "fx_rates.json").read_text(encoding="utf-8"))


def currencies() -> list[str]:
    return sorted(load_rates()["units_per_usd"])


def convert(amount: float, source: str, target: str) -> dict | None:
    """Convert via USD using the stored snapshot. Returns None if nothing needs converting."""
    table = load_rates()
    rates = table["units_per_usd"]
    if source == target or source not in rates or target not in rates:
        return None
    rate = Decimal(str(rates[target])) / Decimal(str(rates[source]))
    places = Decimal("1") if target in table["zero_decimal"] else Decimal("0.01")
    converted = (Decimal(str(amount)) * rate).quantize(places, rounding=ROUND_HALF_UP)
    # Show the rate with enough digits to be meaningful for both strong and weak currencies.
    shown_rate = rate.quantize(Decimal("0.0001") if rate >= Decimal("0.01") else Decimal("0.000001"), rounding=ROUND_HALF_UP)
    return {
        "amount": float(converted),
        "currency": target,
        "rate": float(shown_rate),
        "rates_retrieved": table["retrieved"],
        "decimals": 0 if target in table["zero_decimal"] else 2,
    }
