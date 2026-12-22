"""Turn an engine result + a question intent into a cited answer.

Each answer is a list of "points". A point is one fact in EN and ZH plus the clause
IDs that back it. The points are the single source of truth: the template renderer
prints them as they are, and the LLM is only allowed to rephrase them.
"""
from __future__ import annotations

from . import fx
from .engine import load_rules, rules_of_type
from .locales import facts_language, load_i18n

INTENTS = ["eligibility", "amount", "timing", "appeal", "usage", "revocation", "guarantee", "amendment", "out_of_scope"]
STATIC_INTENTS = {"usage", "guarantee", "amendment"}

def _rule(rule_id: str) -> dict:
    return next(r for r in load_rules()["rules"] if r["id"] == rule_id)


def money(value: float, currency: str) -> str:
    return f"{value:,.2f} {currency}"


def _num(value: float) -> str:
    return f"{value:,.2f}".rstrip("0").rstrip(".") if value % 1 else f"{value:,.0f}"


def _p(en: str, zh: str, clauses: list[str]) -> dict:
    return {"en": en, "zh": zh, "clauses": clauses}


def _failed_points(res: dict) -> list[dict]:
    return [_p(f["en"], f["zh"], f["clause_ids"]) for f in res["failed"]]


def _ignored_points(res: dict) -> list[dict]:
    return [_p(f["en"], f["zh"], f["clause_ids"]) for f in res["ignored_events"]]


def _formula_point(res: dict) -> dict:
    w, cur = res["working"], res["currency"]
    base_note_en = (
        f"Base Spend is the lower of actual spend ({money(w['actual_spend'], cur)}) and the Minimum Spend Amount "
        f"({money(w['minimum_spend_amount'], cur)}), so {money(w['base_spend'], cur)}."
    )
    base_note_zh = (
        f"基准消耗金额取实际消耗（{money(w['actual_spend'], cur)}）与最低消耗金额（{money(w['minimum_spend_amount'], cur)}）"
        f"中较低者，即 {money(w['base_spend'], cur)}。"
    )
    calc = f"({_num(w['target_results'])} - {_num(w['actual_results'])}) x ({_num(w['base_spend'])} / {_num(w['target_results'])})"
    return _p(
        f"{base_note_en} Credit = (Target Results - actual results) x (Base Spend / Target Results) = {calc} = {w['raw_amount']:,.4f}".rstrip("0").rstrip("."),
        f"{base_note_zh}赠款 =（目标成效 − 实际成效）×（基准消耗金额 ÷ 目标成效）= {calc} = {w['raw_amount']:,.4f}".rstrip("0").rstrip("."),
        ["C12"],
    )


def _status_points(res: dict) -> list[dict]:
    """The headline for the account's current status, shared by eligibility/amount/timing."""
    s, cur, w = res["status"], res["currency"], res["working"]
    if s == "not_eligible":
        return [_p("This campaign does not qualify for the rebate, so no Ad Credit is due. The reason:",
                   "该计划不符合返点条件，因此没有广告赠款。原因是：", [])] + _failed_points(res)
    if s == "disqualified":
        return [_p("Eligibility for the rebate was cancelled, so no Ad Credit is due. The reason:",
                   "返点资格已被取消，因此没有广告赠款。原因是：", [])] + _failed_points(res)
    if s == "credit_revoked":
        return [_p(f"A credit of {money(res['issued_amount'], cur)} was issued on {res['issued_date']} and has been revoked.",
                   f"{res['issued_date']} 曾发放 {money(res['issued_amount'], cur)} 赠款，现已被收回。", [])] \
            + _failed_points(res) \
            + [_p(_rule("R31")["text_en"], _rule("R31")["text_zh"], ["C22"])]
    if s == "credit_issued_in_error":
        return [
            _p(f"No credit was due: the campaign reached its target ({_num(w['actual_results'])} results against a target of {_num(w['target_results'])}).",
               f"本不应发放赠款：计划已达到目标成效（实际 {_num(w['actual_results'])}，目标 {_num(w['target_results'])}）。", ["C3", "C12"]),
            _p(f"The {money(res['issued_amount'], cur)} issued on {res['issued_date']} was therefore issued by mistake"
               + (f" and was revoked on {res['revoked_date']}." if res["revoked_date"] else " and may be revoked.")
               + " Credits issued by mistake can be corrected, including by revoking them.",
               f"因此 {res['issued_date']} 发放的 {money(res['issued_amount'], cur)} 属于误发"
               + (f"，已于 {res['revoked_date']} 收回。" if res["revoked_date"] else "，可能会被收回。")
               + "误发的赠款可以被纠正，包括收回。", ["C27"]),
        ]
    if s == "trial_in_progress":
        return [_p(f"The Trial Period is still running; it ends on {res['trial_end_date']}. Nothing is decided until it ends.",
                   f"试投期仍在进行中，将于 {res['trial_end_date']} 结束。结束之前无法确定结果。", ["C3"])]
    if s == "no_credit_target_met":
        return [_p(f"No Ad Credit is due: the campaign reached its target ({_num(w['actual_results'])} results against a target of "
                   f"{_num(w['target_results'])}). Credits are only given when the campaign fails to bring 100% of the Target Results.",
                   f"没有广告赠款：计划已达到目标成效（实际 {_num(w['actual_results'])}，目标 {_num(w['target_results'])}）。"
                   "只有未达到 100% 目标成效时才发放赠款。", ["C3", "C12"])]
    if s == "no_credit_below_threshold":
        return [_formula_point(res),
                _p(f"That is below the minimum issuance amount of 0.01 {cur}, so no Ad Credit is issued.",
                   f"该金额低于 0.01 {cur} 的最低发放金额，因此不发放广告赠款。", ["C25"])]
    amount = money(res["credit_amount"], cur)
    if s == "credit_issued":
        got = money(res["issued_amount"], cur)
        return [_p(f"The account qualified and a credit of {got} was issued on {res['issued_date']}.",
                   f"账户符合条件，已于 {res['issued_date']} 发放 {got} 赠款。", ["C12", "C24"])]
    if s == "credit_pending":
        return [_p(f"The account qualifies for a credit of {amount}. It has not been issued yet.",
                   f"账户符合条件，应得赠款 {amount}，目前尚未发放。", ["C12"])]
    if s == "credit_overdue":
        return [_p(f"The account qualifies for a credit of {amount}, but it has not been issued.",
                   f"账户符合条件，应得赠款 {amount}，但至今尚未发放。", ["C12"])]
    raise ValueError(s)


def _mismatch_points(res: dict) -> list[dict]:
    """The amount on the account differs from what the formula gives: show both, send to a person."""
    if "issued_amount_differs_from_computed" not in res["flags"]:
        return []
    cur, got, calc = res["currency"], res["issued_amount"], res["credit_amount"]
    diff = money(round(abs(got - calc), 2), cur)
    points = [_p(
        f"The amount issued ({money(got, cur)}) does not match the policy formula, which gives {money(calc, cur)}: a difference of {diff}. "
        "I can't tell from the policy which figure is right, so a person needs to check this.",
        f"实际发放的金额（{money(got, cur)}）与按政策公式算出的金额（{money(calc, cur)}）不一致，相差 {diff}。"
        "仅凭政策无法判断哪个数字正确，需要人工核实。", ["C12"])]
    if res["appeal_open"]:
        points.append(_p(f"You can submit a ticket with supporting materials until {res['appeal_deadline']}.",
                         f"您可以在 {res['appeal_deadline']} 之前提交工单并附上证明材料。", ["C28"]))
    else:
        points.append(_p(f"The 7-day window for a ticket closed on {res['appeal_deadline']}; please contact support and mention this difference.",
                         f"提交工单的 7 天期限已于 {res['appeal_deadline']} 截止；请联系客服并说明这一差额。", ["C28"]))
    if got > calc:
        points.append(_p("If the higher amount turns out to be a mistake, the policy allows it to be corrected, including by revoking credits issued by mistake.",
                         "如果多发的部分属于误发，政策允许予以纠正，包括收回误发的赠款。", ["C27"]))
    return points


def _timing_points(res: dict) -> list[dict]:
    s = res["status"]
    audit = _p(f"The final audit is due within 2 business days after the trial ends: by {res['audit_deadline']}.",
               f"最终审核须在试投期结束后 2 个工作日内完成：不晚于 {res['audit_deadline']}。", ["C23"])
    due = _p(f"If eligible, the credit is issued within 2 weeks after the trial ends ({res['trial_end_date']}): by {res['expected_issue_by']}.",
             f"如符合条件，赠款会在试投期结束（{res['trial_end_date']}）后 2 周内发放：不晚于 {res['expected_issue_by']}。", ["C24"])
    if s in ("trial_in_progress", "credit_pending"):
        return [audit, due]
    if s == "credit_overdue":
        return [
            _p(f"The credit was due by {res['expected_issue_by']} (2 weeks after the trial ended on {res['trial_end_date']}) and is now overdue.",
               f"赠款本应在 {res['expected_issue_by']} 前（试投期于 {res['trial_end_date']} 结束后 2 周内）发放，现已逾期。", ["C24"]),
            _p("The policy allows extra days under special circumstances (longer audit, manual review, system anomalies) but does not say how many, so I can't give a new date.",
               "政策允许在特殊情况下（审核延长、人工复核、系统异常等）延后发放，但没有说明延后多少天，因此我无法给出新的日期。", ["C24"]),
        ] + _appeal_points(res)
    if s == "credit_issued":
        return [_p(f"The credit was issued on {res['issued_date']}, inside the 2-week window that ended on {res['expected_issue_by']}."
                   if res["issued_date"] <= res["expected_issue_by"] else
                   f"The credit was issued on {res['issued_date']}, after the 2-week window that ended on {res['expected_issue_by']}.",
                   f"赠款已于 {res['issued_date']} 发放（2 周期限为 {res['expected_issue_by']}）。", ["C24"])]
    return []


def _appeal_points(res: dict) -> list[dict]:
    if res["status"] == "trial_in_progress":
        return [_p("The Trial Period has not ended, so there is nothing to appeal yet. A ticket can be filed within 7 days of receiving the credit, or within 7 days of the trial ending if no credit arrives.",
                   "试投期尚未结束，目前没有可申诉的事项。收到赠款后 7 天内，或未收到赠款时在试投期结束后 7 天内，可以提交工单。", ["C28"])]
    basis_en = f"the credit was received on {res['issued_date']}" if res["appeal_basis"] == "credit_received" \
        else f"no credit was received, so the window runs from the end of the trial on {res['trial_end_date']}"
    basis_zh = f"赠款于 {res['issued_date']} 收到" if res["appeal_basis"] == "credit_received" \
        else f"未收到赠款，申诉期从试投期结束日 {res['trial_end_date']} 起算"
    if res["appeal_open"]:
        points = [_p(f"Yes, a ticket with supporting materials can still be submitted until {res['appeal_deadline']} (7 days; {basis_en}).",
                     f"可以。在 {res['appeal_deadline']} 之前仍可提交工单并附证明材料（7 天期限；{basis_zh}）。", ["C28"])]
    else:
        points = [_p(f"Under the terms, the 7-day window for a ticket closed on {res['appeal_deadline']} ({basis_en}). Missing it counts as waiving the right to request the credit.",
                     f"按条款，提交工单的 7 天期限已于 {res['appeal_deadline']} 截止（{basis_zh}）。逾期视为放弃申请赠款的权利。", ["C28"])]
    if "appeal_window_closed_before_issuance_window" in res["flags"]:
        points.append(_p(
            f"Note: this window closed before the 2-week issuance deadline ({res['expected_issue_by']}). The policy does not resolve that gap, so this case should go to a human support agent.",
            f"注意：该申诉期早于 2 周的发放期限（{res['expected_issue_by']}）截止。政策没有说明如何处理这一空档，建议转人工客服处理。", ["C24", "C28"]))
    return points


def _conversion(intent: str, res: dict, display_currency: str | None) -> dict | None:
    """Convert the credit into the reader's display currency, when the answer states a credit amount."""
    if intent not in ("eligibility", "amount") or res["status"] not in ("credit_pending", "credit_overdue", "credit_issued"):
        return None
    amount = res["issued_amount"] if res["status"] == "credit_issued" else res["credit_amount"]
    conv = fx.convert(amount, res["currency"], display_currency) if display_currency else None
    if conv:
        conv["source_amount"] = amount
    return conv


def _conversion_point(res: dict, conv: dict) -> dict:
    cur = res["currency"]
    original = money(conv["source_amount"], cur)
    converted = f"{conv['amount']:,.{conv['decimals']}f} {conv['currency']}"
    rate = f"{conv['rate']:.6f}".rstrip("0").rstrip(".")
    return _p(
        f"For reference, {original} is about {converted} at an indicative rate of 1 {cur} = {rate} {conv['currency']} "
        f"(rate retrieved {conv['rates_retrieved']}). The credit itself is issued in {cur}; the converted figure is an estimate.",
        f"供参考：{original} 约合 {converted}（参考汇率 1 {cur} = {rate} {conv['currency']}，汇率获取日期 {conv['rates_retrieved']}）。"
        f"赠款以 {cur} 发放，换算金额仅为估算。",
        [],
    )


def build_answer(intent: str, res: dict, display_currency: str | None = None) -> dict:
    """Return {"refused", "points", "citations", "conversion"} for one intent on one evaluated account."""
    if intent == "out_of_scope" or intent not in INTENTS:
        return {"refused": True, "points": [], "citations": [], "conversion": None}

    blocked = res["status"] in ("not_eligible", "disqualified", "credit_revoked", "credit_issued_in_error")

    if intent in STATIC_INTENTS:
        points = [_p(r["text_en"], r["text_zh"], r["clause_ids"]) for r in rules_of_type(intent)]
    elif intent == "revocation":
        # If the account lost its credit or its eligibility, explain that account's own case. This also keeps the
        # answer right when "why was my eligibility cancelled" is read as a revocation question.
        if blocked:
            points = _status_points(res)
        else:
            points = [_p(r["text_en"], r["text_zh"], r["clause_ids"]) for r in rules_of_type("revocation")]
    elif intent == "eligibility":
        points = _status_points(res)
        if not blocked:
            points += _mismatch_points(res) + _ignored_points(res)
            if res["status"] == "credit_overdue":
                points += _timing_points(res)
            elif res["status"] in ("trial_in_progress", "credit_pending"):
                points += _timing_points(res)[-1:]
    elif intent == "amount":
        points = _status_points(res)
        if res["status"] in ("credit_issued", "credit_pending", "credit_overdue"):
            points = [_p(points[0]["en"], points[0]["zh"], ["C12"]), _formula_point(res)] + _mismatch_points(res)
        elif res["status"] == "trial_in_progress":
            points.append(_p("The amount depends on the final results, so it can't be computed yet. Formula: " + _rule("R24")["text_en"],
                             "金额取决于最终成效，目前无法计算。公式：" + _rule("R24")["text_zh"], ["C12"]))
    elif intent == "timing":
        points = _timing_points(res) if not blocked and not res["status"].startswith("no_credit") else _status_points(res)
        if res["status"] == "trial_in_progress":
            points = _status_points(res)[:1] + points
            points[0] = _p(points[0]["en"], points[0]["zh"], [])
    elif intent == "appeal":
        points = _appeal_points(res)

    conversion = _conversion(intent, res, display_currency)
    if conversion:
        points.append(_conversion_point(res, conversion))

    citations = sorted({c for p in points for c in p["clauses"]}, key=lambda c: int(c[1:]))
    return {"refused": False, "points": points, "citations": citations, "conversion": conversion}


def render_template(answer: dict, locale: str) -> str:
    """Plain rendering of the points. Used offline and as the fallback when the LLM output fails the guard.

    Facts exist in English and Chinese. For any other locale this returns the English facts;
    the refusal text, which is fixed, exists in every supported locale.
    """
    if answer["refused"]:
        return load_i18n(locale)["refusal"]
    lang = facts_language(locale)
    lines = []
    for p in answer["points"]:
        cite = " [" + ", ".join(p["clauses"]) + "]" if p["clauses"] else ""
        lines.append(p[lang] + cite)
    return "\n\n".join(lines)
