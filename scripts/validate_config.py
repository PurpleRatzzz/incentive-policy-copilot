"""Validate config/rules.json: JSON schema, clause IDs exist in the policy, clause coverage."""
import json
import re
import sys
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parent.parent


def load_clauses() -> dict[str, str]:
    text = (ROOT / "data" / "policy.md").read_text(encoding="utf-8")
    return dict(re.findall(r"^### (C\d+) · (.+)$", text, flags=re.M))


def main() -> int:
    rules = json.loads((ROOT / "config" / "rules.json").read_text(encoding="utf-8"))
    schema = json.loads((ROOT / "config" / "rules.schema.json").read_text(encoding="utf-8"))
    errors = [e.message for e in jsonschema.Draft202012Validator(schema).iter_errors(rules)]

    clauses = load_clauses()
    cited: set[str] = set()
    ids = [r["id"] for r in rules["rules"]]
    if len(ids) != len(set(ids)):
        errors.append("duplicate rule ids")
    for item in rules["rules"] + rules["offer_parameters"]:
        for cid in item["clause_ids"]:
            cited.add(cid)
            if cid not in clauses:
                errors.append(f"{item.get('id', item.get('name'))}: unknown clause {cid}")

    uncovered = sorted(set(clauses) - cited, key=lambda c: int(c[1:]))
    print(f"rules: {len(rules['rules'])}")
    print(f"clauses in policy: {len(clauses)}")
    print(f"clauses covered by at least one rule: {len(set(clauses) & cited)}")
    print(f"uncovered clauses: {uncovered or 'none'}")
    for e in errors:
        print("ERROR:", e)
    print("OK" if not errors else "FAILED")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
