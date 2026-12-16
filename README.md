# Incentive Policy Copilot

Answers "why wasn't I credited, how much will I get, and when?" for one advertiser, in English or Chinese, and cites the exact policy clause behind every statement.

> **Disclaimer.** Personal project. Not affiliated with, endorsed by, or connected to TikTok. It uses one publicly available policy page and synthetic advertiser data only. No real advertiser, account or internal data is involved. Nothing here is legal or financial advice.

![Screenshot: a Chinese question about an overdue credit, answered with cited clauses](docs/screenshot.png)

## 1. User and pain point

**Users.** Advertisers and agencies enrolled in an ad-credit incentive, and the sales and ops staff who answer their tickets.

**Pain.** Incentive terms are long and legalistic. The answer to "why didn't I get my credit?" depends on conditions scattered across many clauses, plus account facts the advertiser can't easily line up against them. So they open a ticket, and a person reads the policy and the account by hand. The questions repeat: *am I eligible, how much, when, can I appeal.*

**What this tool does.**

1. Turns a policy document into a structured rule config, where every rule points at its source clause.
2. Evaluates one advertiser against that config and explains the result in plain English or Chinese, citing clause IDs.
3. Says so when a question is outside the policy, instead of guessing.

**Policy used.** TikTok's public [Terms and Conditions of New Campaign Rebates](https://ads.tiktok.com/help/article/terms-of-use-website-conversions-campaign-rebate?lang=en) (retrieved 2026-12-16): an advertiser runs a trial campaign, and if it misses its target results they receive ad credits by a formula. It was chosen because it has all the parts of an incentive lifecycle in about 1,500 words: eligibility, conditions, a money formula, cancellation events, audit, payout timing, and an appeal window. Full text with clause IDs C1 to C28: [`data/policy.md`](data/policy.md).

## 2. Why the design is hybrid

| Job | Done by | Why |
|---|---|---|
| Decide eligible or not, compute amount and dates | **Code**, driven by `config/rules.json` | Money answers must be exact, repeatable and auditable. The same input always gives the same output, and every rule can be unit-tested. |
| Work out what the question is asking | **LLM** | People ask the same thing a hundred ways, in two languages. |
| Explain the computed result in plain EN / ZH | **LLM**, checked by a guard | Plain language is what an LLM is good at. It is given facts and may only rephrase them. |
| Citations | **Code** | Each fact carries the clause IDs of the rule that produced it. The LLM never chooses a citation. |

The LLM never sees the raw account data and never does arithmetic. Numbers a user types into the question are never used in the calculation either. After the LLM writes the reply, a **guard** compares the reply with the computed facts: same clause IDs, same dates, no number that isn't in the facts, and not much longer than the facts. If the check fails, the reply is thrown away and a plain template is shown instead. A wrong amount can't reach the user through wording.

The engine also reconciles: if a credit was already issued and its amount differs from what the formula gives, the reply shows both figures and the difference, does not pick a side, and points to the ticket window (C28).

Refusal works the same way: the classifier has an explicit `out_of_scope` intent, and is told that a wrong answer about money is worse than a refusal.

## 3. Architecture

```
            OFFLINE, once per policy version
 data/policy.md ──► LLM extraction ──► rules.llm_draft.json ──► human review ──► config/rules.json
 (clauses C1..C28)  scripts/extract_rules.py                    + JSON schema     (35 rules, each with clause IDs)

            ONLINE, per question
 question ──► (a) LLM: intent + language ──► out_of_scope? ──► fixed refusal, no citations
                         │
                         ▼
 advertiser record ──► deterministic engine (copilot/engine.py) ◄── config/rules.json
                         │   status, amount, dates, failed rules + clause IDs
                         ▼
               facts for this intent (copilot/answer.py)
                         │
                         ▼
              (b) LLM: rephrase facts in EN / ZH
                         │
                         ▼
               guard: citations, dates, numbers match? ── no ──► plain template
                         │ yes
                         ▼
                 answer + cited clauses (verbatim text)
```

| Path | What it is |
|---|---|
| `data/policy.md` | Source policy, source URL, retrieval date, clause IDs |
| `config/rules.json`, `config/rules.schema.json` | Reviewed rule config and its JSON schema |
| `data/advertisers.json` | 30 synthetic accounts, each built to hit one clause or edge case |
| `copilot/engine.py` | Deterministic evaluator (no LLM) |
| `copilot/answer.py` | Picks the facts and clauses for each question type; EN / ZH templates |
| `copilot/llm.py` | The two LLM calls, plus a keyword fallback |
| `copilot/pipeline.py` | Wires it together; contains the guard |
| `eval/` | 30 gold questions, scorer, results |
| `app.py` | Streamlit page |

**Policy to config.** Three things came out of reviewing the config against the text, and they are the reason a person has to sign off on it:

- **The policy doesn't contain its own numbers.** Trial length, target results and minimum daily budget are "indicated in the product interface". They are modelled as per-advertiser *offer parameters*, separate from the rules.
- **Time windows differ by clause.** Changing ad settings cancels eligibility only *before the trial ends* (C14). Editing account information cancels it any time *before the credit is issued* (C17), which is later. Each event rule carries its own window.
- **Unstated conventions are written down, not hidden.** Whether the trial end date is inclusive, what counts as a business day, and how to round are not in the policy. They are listed as explicit assumptions in `date_conventions`.

`config/rules.json` was drafted with an LLM from the clause-tagged policy, validated against the schema, then reviewed clause by clause. `scripts/extract_rules.py` reruns the extraction through the API and prints a clause-by-clause diff against the reviewed config.

## 4. Eval

30 questions with gold answers, **written before the engine existed** (the commit history shows the order). 15 English, 15 Chinese. Gold amounts and dates were worked out by hand.

| Category | Count | Examples |
|---|---|---|
| Eligibility | 10 | not invited, over the campaign cap, pixel sent no data |
| Amount | 1 | baseline formula |
| Timing | 3 | pending, trial still running, audit deadline over a weekend |
| Edge cases | 11 | overspend capped, edit after trial end, below 0.01 threshold, credit revoked, appeal deadline today |
| Out of scope | 5 | tax, credit expiry, another policy, weather, "write my ad copy" |

Three scores per question:

- **Answer correct:** right intent, structured result equals the gold values, and the reply text shows the expected amount and dates. For out-of-scope questions: the tool refused.
- **Citation correct:** every required clause is cited and nothing outside the allowed set is cited.
- **Refusal correct:** refused if and only if it should have.

### Results

| Mode | Answer | Citation | Refusal | Notes |
|---|---|---|---|---|
| No-LLM baseline (keyword routing + templates) | 30/30 | 30/30 | 30/30 | See caveat below |
| LLM (`claude-haiku-5-5`) | not run yet | not run yet | not run yet | Needs an API key: `python eval/run_eval.py --mode llm` |

Per-question table: [`eval/results_offline.md`](eval/results_offline.md).

**Caveat on the baseline number.** The keyword router and the gold questions were written by the same person in the same sitting, so 30/30 mostly shows that the engine, the citations and the scorer agree with the hand-worked gold answers. It says little about how the router handles questions it hasn't seen. The LLM row is the one that tests language understanding, and it will be filled in with whatever the run produces.

Engine and guard unit tests (20, hand-worked cases): `pytest -q`.

## 5. Limitations

- **One policy, one version.** The config is tied to the December 2026 text. If the page changes, nothing detects it.
- **The gold set is small and self-written.** 30 questions, one author, no real ticket data. It can't show how the tool does on real advertiser wording.
- **Review is the bottleneck by design.** LLM extraction is a draft. A wrong rule in `rules.json` would be applied consistently and confidently.
- **Assumptions the policy doesn't settle:** inclusive trial end date, Monday-to-Friday business days with no holiday calendar, half-up rounding to 2 decimals in every currency.
- **Some clauses need human judgement.** "Reasons attributable to you" or "reputation risk" are decided upstream; here they arrive as events on the account. The tool explains them, it doesn't adjudicate them.
- **A policy gap the tool can only flag.** With no credit received, the appeal window is 7 days from trial end (C28), but the credit isn't due for 14 days (C24). An advertiser who waits the full two weeks has already missed the window. The tool states both dates and routes the case to a person.
- **The guard checks form, not meaning.** It catches a changed number, date or citation and off-topic padding. It would not catch a reply that keeps every number but flips "not issued" to "issued". The page shows status, amount and due date straight from the engine next to the text for that reason.
- **Single-turn.** No follow-up questions, no memory, one advertiser at a time.
- **Synthetic data.** Real account data would bring access control, privacy and data-freshness problems that are not addressed.

## 6. Next steps

1. **Policy versioning.** Store each policy version with an effective date; evaluate an account against the version in force when it enrolled; diff rule configs between versions and show what changed for whom.
2. **Agent handoff to support.** When the tool refuses, flags a policy gap, or the advertiser disagrees, open a ticket pre-filled with the computed result, the cited clauses and the account facts, so the agent starts from the diagnosis.
3. **Multi-policy.** Route a question to the right programme first (rebate, coupon, agency incentive), then run the same pipeline. Regional variants become config, not code.
4. **Close the loop with data.** Log intents, refusals and guard rejections. The most-asked questions and the most-failed rules show which clauses confuse advertisers, which is input for rewriting the policy or the enrolment UI.
5. **Reviewer tooling.** Side-by-side clause and extracted rule, with approve / edit, so policy owners can review a config without reading JSON.
6. **Bigger, independent eval.** Questions written by someone else, real (anonymised) ticket phrasing, and an adversarial set for prompt injection and near-scope questions.

## Run it

```bash
pip install -r requirements.txt
```

```bash
export ANTHROPIC_API_KEY=...   # optional; without it the no-LLM baseline runs
```

```bash
streamlit run app.py
```

```bash
python eval/run_eval.py
```

```bash
pytest -q
```

The API key is read from the environment only (or from Streamlit secrets when deployed) and is never written to the repo. Model calls use `claude-haiku-5-5` at low effort: two short calls per question, so the full 30-question eval should cost a few US cents at most. The demo page caps LLM questions per browser session.

**Deploy on Streamlit Community Cloud:** New app → this repo → `app.py` → Advanced settings → Secrets: `ANTHROPIC_API_KEY = "..."`.

## Policy text and data

The policy text in `data/policy.md` belongs to TikTok and is reproduced unmodified, with its source link, for analysis in a non-commercial personal project. All advertiser accounts in `data/advertisers.json` are invented by `scripts/make_mock_data.py`.
