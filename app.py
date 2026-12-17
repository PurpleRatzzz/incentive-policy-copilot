"""Single-page demo. Run: streamlit run app.py"""
import os

import streamlit as st

st.set_page_config(page_title="Incentive Policy Copilot", page_icon="🧾", layout="wide")

# On Streamlit Cloud the key lives in the app's Secrets; locally it comes from the environment.
try:
    if "ANTHROPIC_API_KEY" in st.secrets and not os.environ.get("ANTHROPIC_API_KEY"):
        os.environ["ANTHROPIC_API_KEY"] = st.secrets["ANTHROPIC_API_KEY"]
except Exception:
    pass

from copilot import llm  # noqa: E402
from copilot.answer import money  # noqa: E402
from copilot.engine import load_dataset, load_rules  # noqa: E402
from copilot.pipeline import answer_question  # noqa: E402

MAX_LLM_QUESTIONS = 15   # per browser session, to cap spend on a public demo
MAX_QUESTION_CHARS = 400

SAMPLES = [
    "Why wasn't I credited?",
    "How much ad credit will I get, and how is it calculated?",
    "When will my ad credit arrive?",
    "Can I still file a ticket about this?",
    "为什么我没有收到广告赠款？",
    "我的赠款什么时候能到账？",
    "赠款可以转到我的另一个广告账户吗？",
    "What's the weather in Singapore tomorrow?",
]

dataset = load_dataset()
advertisers = {a["id"]: a for a in dataset["advertisers"]}

st.title("Incentive Policy Copilot")
st.caption(
    "Personal project. Not affiliated with TikTok. Uses public policy text and synthetic advertiser data only. "
    f"Policy: [{load_rules()['policy_title']}]({load_rules()['source_url']}). Data frozen at {dataset['as_of']}."
)

left, right = st.columns([1, 2], gap="large")

with left:
    st.subheader("1. Pick an advertiser")
    linked = st.query_params.get("adv")  # deep link, e.g. ?adv=ADV-024
    adv_id = st.selectbox("Advertiser", list(advertisers), index=list(advertisers).index(linked) if linked in advertisers else 0, format_func=lambda i: f"{i} · {advertisers[i]['name']}", label_visibility="collapsed")
    adv = advertisers[adv_id]
    camp = adv["campaign"]
    st.caption(f"Demo scenario (synthetic account): {adv['edge_case']}")
    yes_no = lambda flag: "yes" if flag else "no"  # noqa: E731
    cur = adv["currency"]
    st.markdown("**Account**")
    st.table({
        "Region / currency": f"{adv['region']} / {cur}",
        "Account created": adv["account_created"],
        "Status at opt-in": adv["account_status_at_enrollment"].replace("_", " "),
        "Segment": adv["segment"].replace("_", " "),
        "Invited to offer": yes_no(adv["invited"]),
        "Campaigns under offer / cap": f"{adv['campaigns_under_offer']} / {adv['campaign_cap']}",
        "Payment status": adv["payment_status"].replace("_", " "),
        "Prior credits": "; ".join(f"{c['program']} {c['amount']}" for c in adv["prior_credits"]) or "none",
    })
    st.markdown("**Trial campaign**")
    st.table({
        "Placed under the offer": yes_no(camp["placed_under_offer"]),
        "Enrolment date": camp["enrollment_date"],
        "Trial period / scheduled": f"{camp['trial_period_days']} days / {camp['scheduled_days']} days",
        "All-day delivery": yes_no(camp["dayparting_all_day"]),
        "Recommended objective settings": yes_no(camp["recommended_settings"]),
        "All interface recommendations": yes_no(camp["followed_recommendations"]),
        "Pixel": f"used, {camp['pixel_events']} events sent" if camp["uses_pixel"] else "not used",
        "Daily budget / minimum": f"{money(camp['daily_budget'], cur)} / {money(camp['minimum_daily_budget'], cur)}",
        "Results": f"{camp['actual_results']} of {camp['target_results']} {camp['result_type']}",
        "Spend / minimum spend": f"{money(camp['actual_spend'], cur)} / {money(camp['minimum_daily_budget'] * camp['trial_period_days'], cur)}",
        "Events": "; ".join(f"{e['date']} {e['type'].replace('_', ' ')}" for e in adv["events"]) or "none",
    })

with right:
    st.subheader("2. Ask a question (English or 中文)")
    sample = st.selectbox("Sample questions", ["(type your own)"] + SAMPLES)
    question = st.text_input("Question", value="" if sample.startswith("(") else sample, max_chars=MAX_QUESTION_CHARS)

    used = st.session_state.setdefault("llm_calls", 0)
    use_llm = llm.llm_available() and used < MAX_LLM_QUESTIONS
    if not llm.llm_available():
        st.info("No API key configured: running the no-LLM baseline (keyword routing, template wording).")
    elif not use_llm:
        st.warning("Demo limit reached for this session: answers now use the no-LLM baseline.")

    if st.button("Ask", type="primary") and question.strip():
        with st.spinner("Checking the rules..."):
            out = answer_question(question.strip(), adv_id, use_llm=use_llm)
        if use_llm:
            st.session_state["llm_calls"] += 1

        st.subheader("3. Answer")
        if out["refused"]:
            st.warning(out["text"])
        else:
            st.markdown(out["text"].replace("\n", "  \n"))
            res = out["result"]
            a, b, c = st.columns(3)
            a.metric("Status", res["status"].replace("_", " "))
            b.metric("Credit", "not known yet" if res["credit_amount"] is None else money(res["credit_amount"], res["currency"]))
            due_statuses = ("trial_in_progress", "credit_pending", "credit_overdue", "credit_issued")
            c.metric("Credit due by", res["expected_issue_by"] if res["status"] in due_statuses else "n/a")

            st.markdown("**Cited clauses**")
            for clause in out["cited_clauses"]:
                with st.expander(f"{clause['id']} · {clause['title']}"):
                    st.write(clause["text"])

        with st.expander("How this answer was produced"):
            st.write(
                f"Question understood as **{out['intent']}** ({out['language']}), by "
                f"{'the LLM' if out['mode'] == 'llm' else 'keyword rules'}. "
                f"Outcome computed by code. Wording: **{out['wording']}**."
            )
            for note in out["notes"]:
                st.write("Note: " + note)
            st.json(out["result"], expanded=False)
