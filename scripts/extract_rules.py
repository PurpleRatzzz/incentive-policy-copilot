"""Step 1 of the pipeline: policy text -> draft rule config, using an LLM.

    python scripts/extract_rules.py

Reads data/policy.md, asks the model for a rule config that follows
config/rules.schema.json, validates the reply against the schema, and writes
config/rules.llm_draft.json. It then prints how the draft differs from the
human-reviewed config/rules.json, clause by clause. The draft is never used by
the engine: a person reviews it and edits config/rules.json.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from copilot import llm  # noqa: E402

SYSTEM = """You convert an advertising incentive policy into a machine-readable rule config.

Return one JSON object that validates against the JSON schema you are given. Nothing else: no prose, no code fence.

How to extract:
- One rule per independent condition. If a clause contains two conditions that can fail separately, write two rules.
- Every rule lists the clause IDs (C1, C2, ...) it comes from. Use only IDs that appear in the policy.
- Cover: who is eligible, conditions the trial campaign must meet, events that cancel eligibility, when a credit is \
triggered, how the amount is calculated, minimum thresholds, audit and payout timing, the appeal window, revocation, \
and restrictions on using the credit.
- Do not invent numbers. If the policy says a value is shown in the product interface rather than in the text, put it \
in offer_parameters, not in a rule.
- For event-based rules, set the window precisely: "during_trial" if the policy says before the end of the Trial \
Period, "before_issuance" if it says before credits are issued, otherwise "any_time".
- text_en / fail_en are plain English; text_zh / fail_zh are the Simplified Chinese equivalents.

Field names available on an advertiser record for `check.field`:
account_status_at_enrollment, segment, invited, campaigns_under_offer, campaign_cap, payment_status,
campaign.placed_under_offer, campaign.recommended_settings, campaign.uses_pixel, campaign.pixel_events,
campaign.scheduled_days, campaign.trial_period_days, campaign.dayparting_all_day, campaign.daily_budget,
campaign.minimum_daily_budget, campaign.followed_recommendations.
Event types for `event.type`: paused_by_advertiser, settings_changed, content_removed, fraud_detected,
account_info_edited, account_suspended, illegal_product, delivery_suspended_advertiser, reputation_suspension,
other_suspension."""


def main() -> int:
    if not llm.llm_available():
        print("Set ANTHROPIC_API_KEY to run the extraction.")
        return 2
    policy = (ROOT / "data" / "policy.md").read_text(encoding="utf-8")
    schema = json.loads((ROOT / "config" / "rules.schema.json").read_text(encoding="utf-8"))

    with llm._get_client().messages.stream(
        model=llm.MODEL,
        max_tokens=32000,
        system=SYSTEM,
        messages=[{"role": "user", "content": f"JSON schema:\n{json.dumps(schema)}\n\nPolicy:\n{policy}"}],
    ) as stream:
        response = stream.get_final_message()
    raw = llm._text(response)
    draft = json.loads(re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M))

    errors = [f"{'/'.join(map(str, e.path))}: {e.message}" for e in jsonschema.Draft202012Validator(schema).iter_errors(draft)]
    out = ROOT / "config" / "rules.llm_draft.json"
    out.write_text(json.dumps(draft, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)}: {len(draft.get('rules', []))} rules, {len(errors)} schema errors")
    for e in errors:
        print("  schema:", e)

    reviewed = json.loads((ROOT / "config" / "rules.json").read_text(encoding="utf-8"))
    by_clause = lambda cfg: {c: sorted(r["type"] for r in cfg["rules"] if c in r["clause_ids"])  # noqa: E731
                             for r in cfg.get("rules", []) for c in r["clause_ids"]}
    d, h = by_clause(draft), by_clause(reviewed)
    print(f"\nreviewed config: {len(reviewed['rules'])} rules. Differences by clause (draft vs reviewed):")
    for clause in sorted(set(d) | set(h), key=lambda c: int(c[1:])):
        if d.get(clause) != h.get(clause):
            print(f"  {clause}: draft {d.get(clause, 'none')} | reviewed {h.get(clause, 'none')}")
    print(f"usage: {response.usage.input_tokens} input tokens, {response.usage.output_tokens} output tokens")
    return 0


if __name__ == "__main__":
    sys.exit(main())
