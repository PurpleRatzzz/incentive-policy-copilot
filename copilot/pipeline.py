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

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_NUMBER = re.compile(r"\d[\d,]*\.?\d*")


def _numbers(text: str) -> set[str]:
    """All numbers in a text, normalised (no thousands separators, no trailing zeros)."""
    found = set()
    for token in _NUMBER.findall(_DATE.sub(" ", text)):
        token = token.replace(",", "").rstrip(".")
        found.add(token.rstrip("0").rstrip(".") if "." in token else token)
    return found


# Phrases that belong to the model talking to itself, never to an advertiser.
_META = re.compile(
    r"\bwait\s*[:,\u2014-]|\bthe facts?\b|\bclause ids?\b|\binstructions?\b|\bcitations?\b|\boutput is\b|\bthe rule says\b|"
    r"\bbrackets?\b|\bi (?:must|should|need to)\b|\blet me\b|\bcorrected reply\b|事实列表|条款编号|指令|方括号",
    re.I,
)
_LATIN_WORD = re.compile(r"[A-Za-z]{2,}")


def guard(text: str, answer: dict, lang: str) -> list[str]:
    """Return the reasons the LLM wording is not faithful to the computed facts (empty = pass)."""
    reference = render_template(answer, lang)
    problems = []
    cited = set(re.findall(r"C\d+", text))
    if cited != set(answer["citations"]):
        problems.append(f"citations {sorted(cited)} != {answer['citations']}")
    missing_dates = set(_DATE.findall(reference)) - set(_DATE.findall(text))
    extra_dates = set(_DATE.findall(text)) - set(_DATE.findall(reference))
    if missing_dates or extra_dates:
        problems.append(f"dates missing {sorted(missing_dates)} extra {sorted(extra_dates)}")
    ref_nums = _numbers(re.sub(r"C\d+", " ", reference))
    extra_nums = _numbers(re.sub(r"C\d+", " ", text)) - ref_nums
    if extra_nums:
        problems.append(f"numbers not in the facts: {sorted(extra_nums)}")
    meta = _META.search(text)
    if meta:
        problems.append(f"reply talks about its own instructions: '{meta.group(0)}'")
    if lang == "zh":
        # A Chinese reply should only contain the Latin words the facts contain (currency codes, status values).
        allowed = {w.lower() for w in _LATIN_WORD.findall(reference)}
        stray = [w for w in _LATIN_WORD.findall(re.sub(r"C\d+", " ", text)) if w.lower() not in allowed]
        if len(stray) > 3:
            problems.append(f"Chinese reply contains English text: {' '.join(stray[:6])}...")
    if len(text) > 2 * len(reference) + 200:
        problems.append(f"reply is {len(text)} characters for {len(reference)} characters of facts")
    return problems


def answer_question(question: str, advertiser_id: str, as_of: date | None = None, use_llm: bool | None = None) -> dict:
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
    lang = routed["language"] if routed["language"] in ("en", "zh") else llm.detect_language(question)

    result = evaluate(get_advertiser(advertiser_id), as_of)
    answer = build_answer(intent, result)

    text = render_template(answer, lang)
    wording = "template"
    if use_llm and not answer["refused"]:
        try:
            candidate = llm.explain_llm(question, answer["points"], lang)
            problems = guard(candidate, answer, lang)
            if problems:
                notes.append("LLM wording rejected by guard: " + "; ".join(problems))
            else:
                text, wording = candidate, "llm"
        except Exception as exc:
            notes.append(f"explainer fell back to template: {type(exc).__name__}")

    clauses = load_clauses()
    return {
        "question": question,
        "advertiser_id": advertiser_id,
        "intent": intent,
        "language": lang,
        "refused": answer["refused"],
        "text": text,
        "citations": answer["citations"],
        "cited_clauses": [{"id": c, **clauses[c]} for c in answer["citations"]],
        "result": result,
        "mode": "llm" if use_llm else "offline",
        "wording": wording,
        "notes": notes,
    }
