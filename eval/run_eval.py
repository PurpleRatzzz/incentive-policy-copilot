"""Run the 30 gold questions and score answer / citation / refusal.

    python eval/run_eval.py                 # LLM mode if ANTHROPIC_API_KEY is set, else offline
    python eval/run_eval.py --mode offline  # keyword classifier + template wording, no API calls

Writes eval/results_<mode>.md and eval/results_<mode>.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from copilot import llm  # noqa: E402
from copilot.locales import in_expected_script, load_locales  # noqa: E402
from copilot.pipeline import answer_question, number_shown  # noqa: E402

DATE_KEYS = ("trial_end_date", "audit_deadline", "expected_issue_by", "appeal_deadline")


def language_ok(gold: dict, out: dict, use_llm: bool) -> tuple[bool, str]:
    """Is the reply in the language of the question?"""
    want = gold["reply_lang"]
    base = load_locales()[want]["base"]
    if out["text_language"].split("-")[0] != base:
        return False, f"reply language {out['text_language']}, want {want}"
    if not in_expected_script(out["text"], want):
        return False, f"reply is not in the script of {want}"
    if use_llm and load_locales()[want]["script"] == "latin":
        seen = llm.identify_language(out["text"])
        if seen != base:
            return False, f"reply reads as '{seen}', want {base}"
    return True, ""


def score(gold: dict, out: dict) -> dict:
    refusal_ok = out["refused"] == gold["should_refuse"]
    if gold["should_refuse"]:
        return {"answer": out["refused"], "citation": not out["citations"], "refusal": refusal_ok, "why": ""}

    why = []
    if out["refused"]:
        why.append("refused an in-scope question")
    elif out["intent"] not in gold["intent"]:
        why.append(f"intent {out['intent']} not in {gold['intent']}")
    for key, want in gold["expect"].items():
        got = out["result"].get(key)
        if got != want:
            why.append(f"{key}: got {got}, want {want}")
        elif key in DATE_KEYS and want not in out["text"]:
            why.append(f"{key} {want} not shown in the reply")
        elif key in ("credit_amount", "base_spend") and want and not number_shown(want, out["text"]):
            why.append(f"{key} {want} not shown in the reply")
    want_conv = gold.get("expect_conversion")
    if want_conv:
        conv = out.get("conversion") or {}
        if (conv.get("amount"), conv.get("currency")) != (want_conv["amount"], want_conv["currency"]):
            why.append(f"conversion: got {conv.get('amount')} {conv.get('currency')}, want {want_conv['amount']} {want_conv['currency']}")
        elif not number_shown(want_conv["amount"], out["text"]):
            why.append(f"converted amount {want_conv['amount']} not shown in the reply")
    answer_ok = not why

    cited = set(out["citations"])
    citation_ok = set(gold["must_cite"]) <= cited <= set(gold["allowed_cite"]) and not out["refused"]
    if not citation_ok:
        why.append(f"cited {sorted(cited)}, must {gold['must_cite']}, allowed {gold['allowed_cite']}")
    return {"answer": answer_ok, "citation": citation_ok, "refusal": refusal_ok, "why": "; ".join(why)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["auto", "llm", "offline"], default="auto")
    parser.add_argument("--questions", default=str(ROOT / "eval" / "questions.json"),
                        help="gold set to run, e.g. a blind set written by someone who has not seen the rules")
    args = parser.parse_args()
    use_llm = llm.llm_available() if args.mode == "auto" else args.mode == "llm"
    if use_llm and not llm.llm_available():
        print("LLM mode needs ANTHROPIC_API_KEY in the environment.")
        return 2
    mode = "llm" if use_llm else "offline"

    gold_path = Path(args.questions)
    gold_set = json.loads(gold_path.read_text(encoding="utf-8"))["questions"]
    name = mode if gold_path.stem == "questions" else f"{gold_path.stem}_{mode}"
    rows = []
    for gold in gold_set:
        out = answer_question(gold["question"], gold["advertiser_id"], use_llm=use_llm,
                              ui_locale=gold.get("ui_locale"), display_currency=gold.get("display_currency"))
        result = score(gold, out)
        if "reply_lang" in gold:
            result["language"], lang_why = language_ok(gold, out, use_llm)
            result["why"] = "; ".join(x for x in (result["why"], lang_why) if x)
        rows.append({"gold": gold, "out": out, "score": result})
        s = result
        print(gold["id"], "answer" if s["answer"] else "ANSWER-FAIL", "cite" if s["citation"] else "CITE-FAIL",
              "refusal" if s["refusal"] else "REFUSAL-FAIL",
              "" if "language" not in s else ("language" if s["language"] else "LANGUAGE-FAIL"), s["why"])

    n = len(rows)
    total = {k: sum(r["score"][k] for r in rows) for k in ("answer", "citation", "refusal")}
    in_scope = [r for r in rows if not r["gold"]["should_refuse"]]
    out_scope = [r for r in rows if r["gold"]["should_refuse"]]
    llm_worded = sum(r["out"]["wording"] == "llm" for r in in_scope)
    guard_rejects = sum(any("rejected by guard" in note for note in r["out"]["notes"]) for r in rows)
    fallbacks = sum(any("fell back" in note for note in r["out"]["notes"]) for r in rows)

    tick = lambda ok: "pass" if ok else "FAIL"  # noqa: E731
    lines = [
        f"# Eval results ({mode} mode, {gold_path.name})",
        "",
        f"- Model: `{llm.MODEL}`" if use_llm else "- No LLM: keyword classifier and template wording",
        f"- **Answer correct: {total['answer']}/{n}**",
        f"- **Citation correct: {total['citation']}/{n}**",
        f"- **Refusal correct: {total['refusal']}/{n}** "
        f"(refused {sum(r['out']['refused'] for r in out_scope)}/{len(out_scope)} out-of-scope, "
        f"wrongly refused {sum(r['out']['refused'] for r in in_scope)}/{len(in_scope)} in-scope)",
    ]
    with_lang = [r for r in rows if "language" in r["score"]]
    if with_lang:
        lines.append(f"- **Reply in the language of the question: {sum(r['score']['language'] for r in with_lang)}/{len(with_lang)}**")
    if use_llm:
        retried = sum(r["out"]["wording"] == "llm" and any("rejected by guard" in n for n in r["out"]["notes"]) for r in in_scope)
        lines += [
            f"- LLM wording passed the faithfulness guard on {llm_worded}/{len(in_scope)} in-scope answers "
            f"({retried} of them on the second attempt; {len(in_scope) - llm_worded} replaced by the template; {fallbacks} API fallbacks)",
        ]
    lines += ["", "| ID | Lang | Category | Account | Intent | Answer | Citation | Refusal | Cited | Notes |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        g, o, s = r["gold"], r["out"], r["score"]
        lines.append(f"| {g['id']} | {g['lang']} | {g['category']} | {g['advertiser_id']} | {o['intent']} | {tick(s['answer'])} | "
                     f"{tick(s['citation'])} | {tick(s['refusal'])} | {', '.join(o['citations']) or '-'} | {s['why']} |")
    by_cat: dict[str, list] = {}
    for r in rows:
        by_cat.setdefault(r["gold"]["category"], []).append(r["score"]["answer"])
    lines += ["", "| Category | Answer correct |", "|---|---|"] + [f"| {c} | {sum(v)}/{len(v)} |" for c, v in by_cat.items()]

    (ROOT / "eval" / f"results_{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (ROOT / "eval" / f"results_{name}.json").write_text(json.dumps(
        [{"id": r["gold"]["id"], "intent": r["out"]["intent"], "refused": r["out"]["refused"], "citations": r["out"]["citations"],
          "wording": r["out"]["wording"], "notes": r["out"]["notes"], "text": r["out"]["text"], **r["score"]} for r in rows],
        indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\n{mode}: answer {total['answer']}/{n}, citation {total['citation']}/{n}, refusal {total['refusal']}/{n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
