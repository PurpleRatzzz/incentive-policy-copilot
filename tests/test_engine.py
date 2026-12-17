"""Hand-worked checks of the deterministic engine. Run: pytest -q"""
import copy
from datetime import date

import pytest

from copilot.answer import build_answer
from copilot.engine import add_business_days, evaluate, get_advertiser, load_clauses, load_rules
from copilot.pipeline import answer_question, guard


def ev(advertiser_id, as_of=None):
    return evaluate(get_advertiser(advertiser_id), as_of)


def test_formula_uses_actual_spend_when_below_minimum():
    r = ev("ADV-001")  # (50-30) * 138.50/50
    assert (r["status"], r["credit_amount"], r["base_spend"]) == ("credit_issued", 55.40, 138.50)


def test_base_spend_is_capped_at_minimum_spend():
    r = ev("ADV-002")  # spent 540, minimum spend 350: (40-10) * 350/40
    assert (r["credit_amount"], r["base_spend"]) == (262.50, 350.00)


def test_zero_results_returns_full_base_spend():
    assert ev("ADV-023")["credit_amount"] == 1400.00


def test_target_met_means_no_credit():
    assert ev("ADV-003")["status"] == "no_credit_target_met"


def test_threshold_is_compared_before_rounding():
    r = ev("ADV-025")  # raw 0.006 would round up to 0.01
    assert r["working"]["raw_amount"] == pytest.approx(0.006)
    assert (r["status"], r["credit_amount"]) == ("no_credit_below_threshold", 0.0)


def test_business_days_skip_the_weekend():
    assert add_business_days(date(2026, 12, 18), 2) == date(2026, 12, 22)  # Fri -> Tue
    assert add_business_days(date(2026, 12, 6), 2) == date(2026, 12, 8)    # Sun -> Tue


def test_pixel_rule_only_applies_when_a_pixel_is_used():
    assert ev("ADV-010")["failed"][0]["rule_id"] == "R7"
    assert ev("ADV-011")["failed"] == []


def test_settings_change_only_counts_inside_the_trial():
    assert ev("ADV-018")["status"] == "disqualified"
    r = ev("ADV-019")
    assert r["status"] == "credit_issued" and r["ignored_events"][0]["clause_ids"] == ["C14"]


def test_account_edit_counts_until_the_credit_is_issued():
    assert ev("ADV-022")["status"] == "disqualified"      # edited after trial end, before issuance
    assert ev("ADV-023")["status"] == "credit_issued"     # edited after issuance


def test_status_moves_with_the_as_of_date():
    assert ev("ADV-002", date(2026, 12, 5))["status"] == "trial_in_progress"
    assert ev("ADV-002", date(2026, 12, 20))["status"] == "credit_pending"
    assert ev("ADV-002", date(2026, 12, 21))["status"] == "credit_overdue"


def test_appeal_window_boundary_and_policy_gap_flag():
    assert ev("ADV-019")["appeal_open"] is True           # deadline is the as-of date itself
    assert ev("ADV-019", date(2026, 12, 17))["appeal_open"] is False
    assert "appeal_window_closed_before_issuance_window" in ev("ADV-024")["flags"]


def test_revoked_and_mistaken_credits():
    assert ev("ADV-021")["status"] == "credit_revoked"
    assert ev("ADV-029")["status"] == "credit_issued_in_error"


def test_every_citation_is_a_real_clause_for_every_account_and_intent():
    clauses = load_clauses()
    for adv in [f"ADV-{n:03d}" for n in range(1, 31)]:
        for intent in ("eligibility", "amount", "timing", "appeal", "usage", "revocation", "guarantee", "amendment"):
            answer = build_answer(intent, ev(adv))
            assert answer["citations"], (adv, intent)
            assert set(answer["citations"]) <= set(clauses)


def test_every_rule_cites_an_existing_clause():
    clauses = load_clauses()
    assert all(set(r["clause_ids"]) <= set(clauses) for r in load_rules()["rules"])


def test_out_of_scope_is_refused_without_citations():
    out = answer_question("What's the weather in Singapore tomorrow?", "ADV-001", use_llm=False)
    assert out["refused"] and out["citations"] == []


def test_guard_rejects_changed_numbers_dates_and_citations():
    answer = build_answer("timing", ev("ADV-002"))
    good = "The audit is due by 2026-12-08 [C23]. Trial ended 2026-12-06; credit within 2 weeks, by 2026-12-20, 2 business days [C24]."
    assert guard(good, answer, "en") == []
    assert guard(good.replace("2026-12-20", "2026-12-21"), answer, "en")
    assert guard(good.replace("[C24]", "[C25]"), answer, "en")
    assert guard(good + " You will get 300 USD.", answer, "en")


def test_guard_rejects_off_topic_padding():
    answer = build_answer("timing", ev("ADV-002"))
    good = "The audit is due by 2026-12-08 [C23]. Trial ended 2026-12-06; credit within 2 weeks, by 2026-12-20, 2 business days [C24]."
    assert guard(good + " 庆历四年春，滕子京谪守巴陵郡。" * 40, answer, "en")


@pytest.mark.parametrize("issued, over", [(50.00, False), (60.00, True)])
def test_issued_amount_is_reconciled_with_the_formula(issued, over):
    adv = copy.deepcopy(get_advertiser("ADV-001"))  # formula gives 55.40
    adv["credit"]["amount"] = issued
    res = evaluate(adv)
    assert "issued_amount_differs_from_computed" in res["flags"]
    assert (res["credit_amount"], res["issued_amount"]) == (55.40, issued)
    answer = build_answer("amount", res)
    text = " ".join(p["en"] for p in answer["points"])
    assert f"{issued:.2f} USD" in text and "55.40 USD" in text
    assert ("C27" in answer["citations"]) is over and "C28" in answer["citations"]


def test_matching_issued_amount_raises_no_flag():
    assert ev("ADV-001")["flags"] == []


def test_guard_rejects_model_self_talk():
    answer = build_answer("eligibility", ev("ADV-006"))
    zh = "您没有收到广告赠款，是因为该计划不符合返点条件：投放时账户状态不是“良好”，当时状态为 restricted [C4]。"
    assert guard(zh, answer, "zh") == []
    leak = zh + "\n\nWait: the rule says every clause ID in the facts must appear at least once. Output is correct."
    assert guard(leak, answer, "zh")
    en = "You were not credited because the account was not in good standing when the campaign was placed (status: restricted) [C4]."
    assert guard(en, build_answer("eligibility", ev("ADV-006")), "en") == []
    assert guard(en + " Let me check the citation again.", answer, "en")
