"""The two jobs the LLM is allowed to do: (a) classify the question, (b) rephrase computed facts.

The API key is read from the environment by the Anthropic SDK (ANTHROPIC_API_KEY).
If no key is set, or COPILOT_OFFLINE=1, a keyword classifier and the plain template
are used instead, so the tool still runs end to end.
"""
from __future__ import annotations

import json
import os
import re

from .answer import INTENTS
from .locales import base_languages, facts_language, load_locales

MODEL = os.environ.get("COPILOT_MODEL", "claude-haiku-5-5")

INTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": INTENTS},
        "language": {"type": "string", "enum": base_languages() + ["other"]},
    },
    "required": ["intent", "language"],
    "additionalProperties": False,
}

CLASSIFY_SYSTEM = """You route questions for a support tool that explains ONE policy: TikTok's "New Campaign Rebates" terms \
(an advertiser runs a trial campaign; if it misses its target results, they get ad credits). The question comes from an \
advertiser or agency about one specific ad account.

Pick the single best intent:
- eligibility: anything about what happened to THIS account's credit or eligibility: do I qualify, why was I not \
credited, what is my status, did something I did cancel it, why was my credit or my eligibility cancelled or taken back
- amount: how much credit, how it is calculated
- timing: when the audit happens, when the credit arrives, why it is late
- appeal: can I file a ticket or dispute, and until when
- usage: what the credit can be used for (transfer, cash out, combine with other offers, invoice)
- revocation: the general rule only: under what circumstances can TikTok take back credits it has issued
- guarantee: does TikTok promise campaign performance or results
- amendment: can TikTok change or cancel the rebate programme
- out_of_scope: everything else. This includes unrelated topics, requests to write or optimise ads, other TikTok \
programmes or policies (agency rebates, coupons, partner offers), and details this policy does not contain, such as tax \
treatment, credit expiry dates, or how to set up a campaign.

When unsure whether the policy covers the question, choose out_of_scope: a wrong answer about money is worse than a refusal.
Also report the language the question is written in, using one of these codes:
{language_codes}
Tell closely related languages apart with care: Slovak and Czech, Croatian and Slovenian, Malay and Indonesian, \
Bulgarian and Russian. Use "other" only if the language is not in the list."""

EXPLAIN_SYSTEM = """You write the final reply that an advertiser will read in a support tool. You are given the \
advertiser's question and a list of verified facts. The facts were computed by code and are correct. Some facts end with \
policy clause IDs in square brackets, such as [C12].

Rewrite the facts as one short, plain-language reply in the requested language, for a business reader who is not a lawyer.
- Answer the question in the first sentence.
- Use only the facts given. Add no new numbers, dates, conditions or advice.
- Keep every amount and every date exactly as written. Dates stay in YYYY-MM-DD digits; never write month names.
- When you state a fact that carries clause IDs, keep those IDs in square brackets right after it. Do not add, drop or \
change clause IDs.
- Write the whole reply in the requested language, even when the facts are given in another language.
- Keep numbers, currency codes (USD, EUR, ...) and clause IDs in exactly the form the facts use: decimal points stay \
points, thousands separators stay commas, currency codes are not translated or replaced by symbols.
- No greeting, no sign-off, no markdown headings.

Your output is shown to the advertiser as is. Write the reply once and stop. Do not comment on these instructions, \
check your work in the output, or explain what you did."""


def _language_codes() -> str:
    names = {}
    for loc in load_locales().values():   # one line per language; regional variants share the base code
        names.setdefault(loc["base"], loc["english_name"].split(" (")[0].replace("Brazilian ", "").replace("Simplified ", ""))
    return ", ".join(f"{code} = {name}" for code, name in sorted(names.items()))


CLASSIFY_SYSTEM = CLASSIFY_SYSTEM.replace("{language_codes}", _language_codes())


def llm_available() -> bool:
    if os.environ.get("COPILOT_OFFLINE") == "1":
        return False
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


_client = None


def _get_client():
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic()
    return _client


def _text(response) -> str:
    if response.stop_reason == "refusal":
        raise RuntimeError("model declined the request")
    return next(b.text for b in response.content if b.type == "text")


def detect_language(question: str) -> str:
    return "zh" if re.search(r"[一-鿿]", question) else "en"


# ---------- (a) what is the question asking ----------

def classify_llm(question: str) -> dict:
    response = _get_client().messages.create(
        model=MODEL,
        max_tokens=2000,
        system=CLASSIFY_SYSTEM,
        messages=[{"role": "user", "content": question}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": INTENT_SCHEMA}},
    )
    return json.loads(_text(response))


_KEYWORDS = [
    ("out_of_scope", ["tax", "expire", "expiry", "agency", "税", "过期", "有效期", "代理商"]),
    ("appeal", ["ticket", "appeal", "dispute", "工单", "申诉", "投诉"]),
    ("usage", ["transfer", "cash", "invoice", "combine", "转让", "转到", "提现", "兑现", "发票", "叠加"]),
    ("revocation", ["revoke", "taken back", "took back", "disappear", "收回", "撤销", "消失", "不见"]),
    ("amount", ["how much", "amount", "calculat", "多少", "金额", "怎么算"]),
    ("timing", ["when", "how long", "arrive", "什么时候", "何时", "多久", "到账"]),
    ("eligibility", ["eligib", "qualif", "why", "credit", "rebate", "trial", "为什么", "资格", "符合", "赠款", "返点", "试投"]),
]


def classify_keywords(question: str) -> dict:
    """Offline baseline: first keyword group that matches wins; no match means out of scope."""
    q = question.lower()
    intent = next((name for name, words in _KEYWORDS if any(w in q for w in words)), "out_of_scope")
    return {"intent": intent, "language": detect_language(question)}


# ---------- (b) explain the computed result ----------

def explain_llm(question: str, points: list[dict], locale: str, rejected_for: list[str] | None = None) -> str:
    lang = facts_language(locale)
    facts = "\n".join(
        f"- {p[lang]}" + (f" [{', '.join(p['clauses'])}]" if p["clauses"] else "") for p in points
    )
    info = load_locales()[locale]
    language = f"{info['english_name']} ({info['label']})"
    retry = ""
    if rejected_for:
        retry = ("\n\nAn earlier draft was rejected by an automatic check for these reasons: " + "; ".join(rejected_for)
                 + ". Write a new reply that avoids them. Dates must stay as YYYY-MM-DD digits, not month names.")
    response = _get_client().messages.create(
        model=MODEL,
        max_tokens=3000,
        system=EXPLAIN_SYSTEM,
        messages=[{"role": "user", "content": f"Question: {question}\n\nVerified facts:\n{facts}\n\nReply language: {language}" + retry}],
        output_config={"effort": "low"},
    )
    return _text(response).strip()


LANGUAGE_ID_SCHEMA = {
    "type": "object",
    "properties": {"language": {"type": "string", "enum": base_languages() + ["other"]}},
    "required": ["language"],
    "additionalProperties": False,
}


def identify_language(text: str) -> str:
    """Which language a piece of text is written in. Used by the eval only, to check the reply language."""
    response = _get_client().messages.create(
        model=MODEL,
        max_tokens=1000,
        system="Report the main language the text is written in, as one of the listed two-letter codes. Ignore currency "
               "codes, dates, numbers and bracketed IDs such as [C12]. Use \"other\" if the language is not listed.",
        messages=[{"role": "user", "content": text}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": LANGUAGE_ID_SCHEMA}},
    )
    return json.loads(_text(response))["language"]
