"""Supported languages (config/locales.json) and their interface text (i18n/<code>.json)."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# What a reply in a non-Latin-script language must contain at least some of.
SCRIPT_PATTERN = {
    "han": r"[\u4e00-\u9fff]",
    "kana": r"[\u3040-\u30ff]",
    "hangul": r"[\uac00-\ud7af]",
    "cyrillic": r"[\u0400-\u04ff]",
    "thai": r"[\u0e00-\u0e7f]",
    "arabic": r"[\u0600-\u06ff]",
    "greek": r"[\u0370-\u03ff]",
}


@lru_cache
def load_locales() -> dict[str, dict]:
    data = json.loads((ROOT / "config" / "locales.json").read_text(encoding="utf-8"))
    return {loc["code"]: loc for loc in data["locales"]}


def base_languages() -> list[str]:
    """Distinct languages, ignoring regional variants (en-GB, es-419)."""
    return sorted({loc["base"] for loc in load_locales().values()})


def resolve_locale(language: str, ui_locale: str | None = None) -> str:
    """Pick the reply locale for a detected language.

    A classifier can tell Spanish from French, but not Spain's Spanish from Latin America's.
    So if the page is already set to a variant of the detected language, that variant is used.
    Anything unsupported falls back to English.
    """
    locales = load_locales()
    base = language.split("-")[0]
    if ui_locale in locales and locales[ui_locale]["base"] == base:
        return ui_locale
    if language in locales:
        return language
    return base if base in locales else "en"


def disambiguate(language: str, text: str) -> str:
    """Fix the one confusion seen in testing: the classifier often reads Slovak as Czech.

    The two are told apart by letters only one of them uses (Czech: ě ř ů; Slovak: ä ľ ĺ ŕ ô, and -ť infinitives).
    """
    if language not in ("cs", "sk"):
        return language
    lower = text.lower()
    czech = len(re.findall(r"[ěřů]", lower))
    slovak = len(re.findall(r"[äľĺŕô]|ť\b", lower))
    if slovak > czech:
        return "sk"
    if czech > slovak:
        return "cs"
    return language


def facts_language(locale: str) -> str:
    """Facts are written in English and Chinese; every other language is worded from the English facts."""
    return "zh" if locale == "zh" else "en"


def in_expected_script(text: str, locale: str) -> bool:
    """For non-Latin-script languages, check that the reply is really in that script."""
    script = load_locales()[locale]["script"]
    return script == "latin" or bool(re.search(SCRIPT_PATTERN[script], text))


@lru_cache
def load_i18n(locale: str) -> dict:
    """Interface text for a locale. Missing files or keys fall back to English."""
    english = json.loads((ROOT / "i18n" / "en.json").read_text(encoding="utf-8"))
    locales = load_locales()
    alias = {"en-GB": "en"}.get(locale, locale)
    path = ROOT / "i18n" / f"{alias}.json"
    if alias == "en" or locale not in locales or not path.exists():
        return english
    local = json.loads(path.read_text(encoding="utf-8"))
    merged = {}
    for section, default in english.items():
        got = local.get(section, default)
        merged[section] = {**default, **got} if isinstance(default, dict) else (got or default)
    return merged
