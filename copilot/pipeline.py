"""question + advertiser -> cited answer. Wires the three stages together:

1. LLM (or keyword fallback) classifies the question.
2. Deterministic engine evaluates the account; answer.py selects the facts and clauses.
3. LLM rephrases the facts; a guard checks the wording against the facts and falls
   back to the plain template if the model changed a number, a date or a citation.
"""
from __future__ import annotations

import re
from datetime import date

from . import llm
from .answer import INTENTS, build_answer, render_template
from .engine import evaluate, get_advertiser, load_clauses
from .locales import disambiguate, facts_language, in_expected_script, load_locales, resolve_locale

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_SPACES = " \u00a0\u202f\u2009"
# A number, possibly with thousands groups separated by spaces ("1 400,00", as in Swedish or Polish).
_NUMBER = re.compile(rf"\d{{1,3}}(?:[{_SPACES}]\d{{3}})+(?:[.,]\d+)?|\d[\d.,]*\d|\d")


def _canon(value: str) -> str | None:
    try:
        number = float(value)
    except ValueError:
        return None
    return f"{number:.6f}".rstrip("0").rstrip(".")


def _readings(token: str) -> set[str]:
    """Every value a number token could mean, depending on the locale that wrote it.

    "1,400.00" (English), "1.400,00" (German, Vietnamese) and "1 400,00" (Swedish, Polish) are all 1400.
    """
    compact = re.sub(rf"[{_SPACES}]", "", token)
    readings = {_canon(compact.replace(",", "")), _canon(compact.replace(".", "").replace(",", "."))}
    return {r for r in readings if r is not None}


def _numbers(text: str) -> set[str]:
    """All numbers in a text written in this project's own format (1,400.00), in canonical form."""
    return {_canon(token.replace(",", "")) for token in _NUMBER.findall(_DATE.sub(" ", text))} - {None}


def number_shown(value: float, text: str) -> bool:
    """Does the text state this number, in any locale's number format?"""
    want = _canon(str(value))
    return any(want in _readings(token) for token in _NUMBER.findall(_DATE.sub(" ", text)))


def _unknown_numbers(text: str, known: set[str]) -> list[str]:
    """Numbers in the reply that are not in the facts, whatever number format the reply uses."""
    unknown = []
    for token in _NUMBER.findall(_DATE.sub(" ", text)):
        if _readings(token) & known:
            continue
        # "10 350" may be two separate numbers that happen to sit next to each other.
        parts = re.split(rf"[{_SPACES}]", token)
        if len(parts) > 1 and all(_readings(part) & known for part in parts):
            continue
        unknown.append(token)
    return unknown


# Phrases that belong to the model talking to itself, never to an advertiser.
_META_ANY = (r"\bwait\s*[:,\u2014-]|\bthe facts?\b|\bclause ids?\b|\boutput is\b|\bthe rule says\b|"
             r"\bi (?:must|should|need to)\b|\blet me\b|\bcorrected reply\b|事实列表|条款编号|指令|方括号")
# "instructions" and "citations" are ordinary words in French, so they are only checked in English and Chinese replies.
_META_EN = r"|\binstructions?\b|\bcitations?\b|\bbrackets?\b"
_META = {True: re.compile(_META_ANY + _META_EN, re.I), False: re.compile(_META_ANY, re.I)}
_LATIN_WORD = re.compile(r"[A-Za-z]{2,}")
_LATIN_OK = {"pixel", "tiktok", "ads", "manager"}


def guard(text: str, answer: dict, locale: str) -> list[str]:
    """Return the reasons the LLM wording is not faithful to the computed facts (empty = pass).

    Every check works on clause IDs, dates, numbers and script, so it is the same for all languages.
    """
    reference = render_template(answer, locale)
    problems = []
    cited = set(re.findall(r"C\d+", text))
    if cited != set(answer["citations"]):
        problems.append(f"citations {sorted(cited)} != {answer['citations']}")
    missing_dates = set(_DATE.findall(reference)) - set(_DATE.findall(text))
    extra_dates = set(_DATE.findall(text)) - set(_DATE.findall(reference))
    if missing_dates or extra_dates:
        problems.append(f"dates missing {sorted(missing_dates)} extra {sorted(extra_dates)}")
    extra_nums = _unknown_numbers(re.sub(r"C\d+", " ", text), _numbers(re.sub(r"C\d+", " ", reference)))
    if extra_nums:
        problems.append(f"numbers not in the facts: {sorted(set(extra_nums))}")
    meta = _META[locale in ("en", "en-GB", "zh")].search(text)
    if meta:
        problems.append(f"reply talks about its own instructions: '{meta.group(0)}'")

    script = load_locales()[locale]["script"]
    if not in_expected_script(text, locale):
        problems.append(f"reply is not written in the expected script ({script})")
    if script != "latin":
        # A reply in Chinese, Thai, Arabic... should contain few Latin words: currency codes, product names,
        # and whatever raw values the facts quote. A run of English is the model leaking or not translating.
        allowed = _LATIN_OK | ({w.lower() for w in _LATIN_WORD.findall(reference)} if locale == "zh" else set())
        stray = [w for w in _LATIN_WORD.findall(re.sub(r"C\d+", " ", text)) if w.lower() not in allowed and not w.isupper()]
        if len(stray) > (3 if locale == "zh" else 6):
            problems.append(f"reply contains English text: {' '.join(stray[:6])}...")
    if len(text) > 2 * len(reference) + 200:
        problems.append(f"reply is {len(text)} characters for {len(reference)} characters of facts")
    return problems


def answer_question(question: str, advertiser_id: str, as_of: date | None = None, use_llm: bool | None = None,
                    ui_locale: str | None = None, display_currency: str | None = None) -> dict:
    """Answer one question about one advertiser.

    ui_locale: the page language, used only to pick a regional variant (es vs es-419).
    display_currency: if set and different from the account currency, the reply adds an indicative conversion.
    """
    use_llm = llm.llm_available() if use_llm is None else use_llm
    notes = []

    routed = None
    if use_llm:
        try:
            routed = llm.classify_llm(question)
        except Exception as exc:  # network, quota, declined: fall back, never guess
            notes.append(f"classifier fell back to keywords: {type(exc).__name__}")
    if routed is None:
        routed = llm.classify_keywords(question)
    intent = routed["intent"] if routed["intent"] in INTENTS else "out_of_scope"
    locale = resolve_locale(disambiguate(routed["language"], question), ui_locale)

    result = evaluate(get_advertiser(advertiser_id), as_of)
    answer = build_answer(intent, result, display_currency)

    # Start from the template. Facts exist in English and Chinese, so for other languages the
    # safe fallback is English; the fixed refusal text exists in every language.
    text = render_template(answer, locale)
    text_language = locale if answer["refused"] else facts_language(locale)
    wording = "template"
    if use_llm and not answer["refused"]:
        problems: list[str] = []
        try:
            for _attempt in range(2):   # one rewrite if the guard rejects the first wording
                candidate = llm.explain_llm(question, answer["points"], locale, rejected_for=problems)
                problems = guard(candidate, answer, locale)
                if not problems:
                    text, wording, text_language = candidate, "llm", locale
                    break
                notes.append("LLM wording rejected by guard: " + "; ".join(problems))
        except Exception as exc:
            notes.append(f"explainer fell back to template: {type(exc).__name__}")

    clauses = load_clauses()
    return {
        "question": question,
        "advertiser_id": advertiser_id,
        "intent": intent,
        "language": locale,
        "text_language": text_language,
        "refused": answer["refused"],
        "text": text,
        "citations": answer["citations"],
        "cited_clauses": [{"id": c, **clauses[c]} for c in answer["citations"]],
        "conversion": answer["conversion"],
        "result": result,
        "mode": "llm" if use_llm else "offline",
        "wording": wording,
        "notes": notes,
    }
