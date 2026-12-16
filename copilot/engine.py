"""Deterministic rule evaluator. No LLM is involved in anything in this file.

Given the rule config and one advertiser record, it decides the outcome (status),
the credit amount, and every date. All money math uses Decimal.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CENT = Decimal("0.01")


# ---------- loading ----------

@lru_cache
def load_rules() -> dict:
    return json.loads((ROOT / "config" / "rules.json").read_text(encoding="utf-8"))


@lru_cache
def load_dataset() -> dict:
    return json.loads((ROOT / "data" / "advertisers.json").read_text(encoding="utf-8"))


@lru_cache
def load_clauses() -> dict[str, dict[str, str]]:
    """Clause ID -> {title, text}, parsed from data/policy.md."""
    text = (ROOT / "data" / "policy.md").read_text(encoding="utf-8")
    parts = re.split(r"^### (C\d+) · (.+)$", text, flags=re.M)
    clauses = {}
    for i in range(1, len(parts), 3):
        body = re.split(r"^(?:## |§)", parts[i + 2], flags=re.M)[0].strip()
        clauses[parts[i]] = {"title": parts[i + 1].strip(), "text": body}
    return clauses


def get_advertiser(advertiser_id: str) -> dict:
    for adv in load_dataset()["advertisers"]:
        if adv["id"] == advertiser_id:
            return adv
    raise KeyError(advertiser_id)


def rules_of_type(rule_type: str) -> list[dict]:
    return [r for r in load_rules()["rules"] if r["type"] == rule_type]


def rule_param(rule_type: str, name: str) -> Any:
    for r in rules_of_type(rule_type):
        if name in r.get("params", {}):
            return r["params"][name]
    raise KeyError(name)


# ---------- small helpers ----------

def _get(record: dict, path: str) -> Any:
    value: Any = record
    for key in path.split("."):
        value = value[key]
    return value


def _holds(cond: dict, record: dict) -> bool:
    left = _get(record, cond["field"])
    right = _get(record, cond["value_field"]) if "value_field" in cond else cond.get("value")
    op = cond["op"]
    if op == "is_true":
        return left is True
    if op == "eq":
        return left == right
    if op == "in":
        return left in right
    if op == "gte":
        return left >= right
    if op == "lte":
        return left <= right
    raise ValueError(f"unknown op {op}")


def _fill(template: str, record: dict, **extra: Any) -> str:
    def sub(match: re.Match) -> str:
        key = match.group(1)
        return str(extra[key] if key in extra else _get(record, key))
    return re.sub(r"\{([\w.]+)\}", sub, template)


def add_business_days(start: date, n: int) -> date:
    day = start
    while n > 0:
        day += timedelta(days=1)
        if day.weekday() < 5:
            n -= 1
    return day


def _finding(rule: dict, record: dict, **extra: Any) -> dict:
    return {
        "rule_id": rule["id"],
        "clause_ids": rule["clause_ids"],
        "en": _fill(rule["fail_en"], record, **extra),
        "zh": _fill(rule["fail_zh"], record, **extra),
    }


# ---------- the evaluator ----------

def evaluate(adv: dict, as_of: date | None = None) -> dict:
    """Evaluate one advertiser against the rule config. Pure function of its inputs."""
    as_of = as_of or date.fromisoformat(load_dataset()["as_of"])
    camp = adv["campaign"]
    credit = adv.get("credit")

    start = date.fromisoformat(camp["enrollment_date"])
    trial_end = start + timedelta(days=camp["trial_period_days"] - 1)
    audit_deadline = add_business_days(trial_end, rule_param("timing", "audit_business_days"))
    issue_by = trial_end + timedelta(days=rule_param("timing", "issue_within_days"))
    issued_date = date.fromisoformat(credit["issued_date"]) if credit else None

    failed: list[dict] = []          # rules that block or cancel the credit
    ignored: list[dict] = []         # events that look disqualifying but fall outside the rule's window
    disqualified = False
    not_eligible = False

    for rule in load_rules()["rules"]:
        if rule["type"] not in ("eligibility", "trial_condition", "disqualification"):
            continue
        if "applies_if" in rule and not _holds(rule["applies_if"], adv):
            continue
        if "check" in rule:
            if not _holds(rule["check"], adv):
                failed.append(_finding(rule, adv))
                not_eligible = True
            continue
        window = rule["event"]["window"]
        for event in adv["events"]:
            if event["type"] != rule["event"]["type"]:
                continue
            when = date.fromisoformat(event["date"])
            in_window = (
                window == "any_time"
                or (window == "during_trial" and when <= trial_end)
                or (window == "before_issuance" and (issued_date is None or when < issued_date))
            )
            if in_window:
                failed.append(_finding(rule, adv, event_date=event["date"]))
                if rule["type"] == "disqualification":
                    disqualified = True
                else:
                    not_eligible = True
            else:
                why_en = ("after the Trial Period ended on " + trial_end.isoformat()) if window == "during_trial" \
                    else ("after the Ad Credits were issued on " + issued_date.isoformat())
                why_zh = ("发生在试投期结束（" + trial_end.isoformat() + "）之后") if window == "during_trial" \
                    else ("发生在广告赠款发放（" + issued_date.isoformat() + "）之后")
                ignored.append({
                    "rule_id": rule["id"], "clause_ids": rule["clause_ids"],
                    "en": f"The {event['type'].replace('_', ' ')} event on {event['date']} does not cancel eligibility: it happened {why_en}.",
                    "zh": f"{event['date']} 的变更不影响资格：它{why_zh}。",
                })

    # Money math (computed for every account so the UI can show the working).
    target = Decimal(str(camp["target_results"]))
    actual = Decimal(str(camp["actual_results"]))
    min_spend = Decimal(str(camp["minimum_daily_budget"])) * camp["trial_period_days"]
    base_spend = min(Decimal(str(camp["actual_spend"])), min_spend)
    raw = max(target - actual, Decimal(0)) * base_spend / target
    threshold = Decimal(str(rule_param("threshold", "min_issue_amount")))
    amount = raw.quantize(CENT, rounding=ROUND_HALF_UP)

    trial_over = as_of > trial_end
    if not_eligible:
        status = "not_eligible"
    elif disqualified:
        status = "credit_revoked" if credit else "disqualified"
    elif not trial_over:
        status = "trial_in_progress"
    elif actual >= target:
        status = "credit_issued_in_error" if credit else "no_credit_target_met"
    elif raw < threshold:
        status = "no_credit_below_threshold"
    elif credit:
        status = "credit_revoked" if credit["revoked"] else "credit_issued"
    else:
        status = "credit_pending" if as_of <= issue_by else "credit_overdue"

    credit_due = status in ("credit_pending", "credit_overdue", "credit_issued")
    if status == "trial_in_progress":
        credit_amount = None
    else:
        credit_amount = float(amount) if credit_due else 0.0

    # Appeal window: 7 days from receipt, or from trial end if nothing was received.
    appeal_days = rule_param("appeal", "appeal_window_days")
    appeal_basis = issued_date if credit else trial_end
    appeal_deadline = appeal_basis + timedelta(days=appeal_days)
    appeal_open = trial_over and as_of <= appeal_deadline

    flags = []
    if not credit and status in ("credit_pending", "credit_overdue") and as_of > appeal_deadline:
        # Literal reading of C24 + C28: the no-credit appeal window (7 days) closes
        # before the issuance window (14 days) does.
        flags.append("appeal_window_closed_before_issuance_window")

    if status == "credit_issued" and Decimal(str(credit["amount"])).quantize(CENT) != amount:
        # The ledger and the formula disagree. Report both; never pick a side silently.
        flags.append("issued_amount_differs_from_computed")

    return {
        "advertiser_id": adv["id"],
        "as_of": as_of.isoformat(),
        "status": status,
        "credit_amount": credit_amount,
        "currency": adv["currency"],
        "working": {
            "target_results": camp["target_results"],
            "actual_results": camp["actual_results"],
            "actual_spend": camp["actual_spend"],
            "minimum_spend_amount": float(min_spend),
            "base_spend": float(base_spend),
            "raw_amount": float(raw),
        },
        "base_spend": float(base_spend),
        "trial_end_date": trial_end.isoformat(),
        "audit_deadline": audit_deadline.isoformat(),
        "expected_issue_by": issue_by.isoformat(),
        "issued_date": credit["issued_date"] if credit else None,
        "issued_amount": credit["amount"] if credit else None,
        "revoked_date": credit["revoked_date"] if credit else None,
        "appeal_basis": "credit_received" if credit else "trial_end",
        "appeal_deadline": appeal_deadline.isoformat(),
        "appeal_open": appeal_open,
        "failed": failed,
        "ignored_events": ignored,
        "flags": flags,
    }
