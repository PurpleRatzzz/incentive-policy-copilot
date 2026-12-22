"""Translate the interface text (i18n/en.json) into every supported language with an LLM.

    python scripts/translate_ui.py            # all languages whose file is missing or incomplete
    python scripts/translate_ui.py de ja      # only these
    python scripts/translate_ui.py --force    # redo everything

English (i18n/en.json) and Chinese (i18n/zh.json) are written by hand and are never overwritten.
Each translation is checked by code before it is saved: same keys, placeholders such as {n}
intact, bold markers intact, clause IDs unchanged, no new numbers. A string that fails the check
is dropped, so the page shows the English text for it instead of a broken translation.
"""
from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from copilot import llm  # noqa: E402
from copilot.locales import load_locales  # noqa: E402

HAND_WRITTEN = {"en", "zh"}
ALIASES = {"en-GB"}  # served from en.json

SYSTEM = """You localise the interface text of a small web tool for advertisers. The tool explains an ad-credit rebate \
policy: an advertiser runs a trial campaign and, if it misses its target results, receives ad credits.

You are given a JSON object of English strings. Return one JSON object with exactly the same structure and keys, with \
every string value translated into the target language. Return only the JSON.

Rules:
- Write natural, concise interface text, the way a professional product in that language would.
- Keep placeholders in curly braces ({n}, {amount}, {title}, ...) exactly as they are.
- Write numbers with Western digits (0-9) and keep the decimal point as it is in the source.
- Keep markdown markers (**), numbers, dates, currency codes, clause IDs such as C12, account IDs, and the product \
names TikTok, TikTok Ads Manager and Pixel unchanged.
- Translate the keys under "values" as short labels (they are status names shown in a table).
- "samples" are questions an advertiser might type; "refusal" is the message shown when a question is out of scope.
- "scenarios" are one-line notes describing why each demo account exists."""

_PLACEHOLDER = re.compile(r"\{[a-z_]+\}")
_CLAUSE = re.compile(r"C\d+")
_NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)?")


def _strings(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _strings(value, f"{path}/{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _strings(value, f"{path}/{i}")
    else:
        yield path, node


def _problem(source: str, target) -> str | None:
    if not isinstance(target, str) or (source and not target.strip()):
        return "missing or empty"
    if sorted(_PLACEHOLDER.findall(source)) != sorted(_PLACEHOLDER.findall(target)):
        return "placeholders changed"
    if source.count("**") != target.count("**"):
        return "bold markers changed"
    if sorted(_CLAUSE.findall(source)) != sorted(_CLAUSE.findall(target)):
        return "clause IDs changed"
    # A translation may spell a number out ("day 4" -> "vierten Tag") or write a word as a digit
    # ("zero events" -> "0"), but must not introduce any other number.
    known = {float(n) for n in _NUMBER.findall(_CLAUSE.sub(" ", source))} | {float(n) for n in range(0, 11)}
    if any(float(n) not in known for n in _NUMBER.findall(_CLAUSE.sub(" ", target))):
        return "new number introduced"
    return None


def _lookup(node, path: str):
    for part in path.strip("/").split("/"):
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node


def translate(code: str, english: dict) -> tuple[str, int, list[str]]:
    info = load_locales()[code]
    draft = None
    for _attempt in range(3):  # the reply is occasionally not valid JSON; ask again
        with llm._get_client().messages.stream(
            model=llm.MODEL,
            max_tokens=32000,
            system=SYSTEM,
            messages=[{"role": "user", "content": f"Target language: {info['english_name']} ({info['label']})\n\n"
                                                  + json.dumps(english, ensure_ascii=False)}],
        ) as stream:
            raw = llm._text(stream.get_final_message())
        try:
            text = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
            draft, _end = json.JSONDecoder().raw_decode(text)
            break
        except json.JSONDecodeError:
            continue
    if not isinstance(draft, dict):
        return code, 0, ["no valid JSON after 3 attempts; nothing saved"]

    kept: dict = {}
    dropped = []
    for path, source in _strings(english):
        try:
            target = _lookup(draft, path)
        except (KeyError, IndexError, TypeError):
            target = None
        problem = _problem(source, target)
        if problem:
            dropped.append(f"{path}: {problem}")
            continue
        section, _, rest = path.strip("/").partition("/")
        if not rest:                       # top-level string, e.g. "refusal"
            kept[section] = target
        elif isinstance(english[section], list):
            kept.setdefault(section, list(english[section]))[int(rest)] = target
        else:
            kept.setdefault(section, {})[rest] = target
    (ROOT / "i18n" / f"{code}.json").write_text(json.dumps(kept, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return code, sum(1 for _ in _strings(english)) - len(dropped), dropped


def main() -> int:
    if not llm.llm_available():
        print("Set ANTHROPIC_API_KEY to run the translation.")
        return 2
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    force = "--force" in sys.argv
    english = json.loads((ROOT / "i18n" / "en.json").read_text(encoding="utf-8"))
    total = sum(1 for _ in _strings(english))

    def complete(code: str) -> bool:
        path = ROOT / "i18n" / f"{code}.json"
        return path.exists() and sum(1 for _ in _strings(json.loads(path.read_text(encoding="utf-8")))) >= total

    todo = [c for c in load_locales() if c not in HAND_WRITTEN | ALIASES and (not args or c in args)
            and (force or args or not complete(c))]
    with ThreadPoolExecutor(6) as pool:
        for code, ok, dropped in pool.map(lambda c: translate(c, english), todo):
            print(f"{code}: {ok}/{total} strings kept")
            for line in dropped:
                print("   dropped", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
