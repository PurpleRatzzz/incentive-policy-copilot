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

from copilot import fx, llm  # noqa: E402
from copilot.answer import money  # noqa: E402
from copilot.engine import load_dataset, load_rules  # noqa: E402
from copilot.locales import load_i18n, load_locales  # noqa: E402
from copilot.pipeline import answer_question  # noqa: E402

MAX_LLM_QUESTIONS = 15   # per browser session, to cap spend on a public demo
MAX_QUESTION_CHARS = 400
REVIEWED_LOCALES = ("en", "en-GB", "zh")   # interface text written by hand; the rest is machine-translated

# ---------- language and display currency (also settable with ?lang=de) ----------

locales = load_locales()
codes = list(locales)
title_col, lang_col, cur_col = st.columns([4, 1, 1])
with lang_col:
    linked_lang = st.query_params.get("lang")
    ui = st.selectbox("🌐 Language", codes, index=codes.index(linked_lang) if linked_lang in locales else codes.index("en"),
                      format_func=lambda code: locales[code]["label"])
i18n = load_i18n(ui)


def t(key: str, **kwargs) -> str:
    text = i18n["ui"][key]
    return text.format(**kwargs) if kwargs else text


def val(value: str) -> str:
    """Show a value stored in the data (a status, a segment, an event type) in the page language."""
    return i18n["values"].get(value, value.replace("_", " "))


def yes_no(flag: bool) -> str:
    return t("yes") if flag else t("no")


with cur_col:
    all_currencies = fx.currencies()
    # Keyed by language, so switching language resets the choice to that language's usual currency.
    display_currency = st.selectbox(t("display_currency"), all_currencies, key=f"display_currency_{ui}",
                                    index=all_currencies.index(locales[ui]["currency"]))

if locales[ui]["rtl"]:
    st.markdown("<style>.stApp, .stApp p, .stApp label, .stApp table {direction: rtl; text-align: right;}</style>",
                unsafe_allow_html=True)

dataset = load_dataset()
advertisers = {a["id"]: a for a in dataset["advertisers"]}

with title_col:
    st.title("Incentive Policy Copilot")
    if t("subtitle"):
        st.subheader(t("subtitle"))
st.caption(t("disclaimer", title=load_rules()["policy_title"], url=load_rules()["source_url"], as_of=dataset["as_of"]))
if ui not in REVIEWED_LOCALES:
    st.caption(t("machine_translated"))


def approx(amount: float, currency: str) -> str | None:
    """Indicative conversion into the display currency, for showing next to an amount."""
    conv = fx.convert(amount, currency, display_currency)
    if not conv:
        return None
    return t("approx", amount=f"{conv['amount']:,.{conv['decimals']}f} {conv['currency']}", date=conv["rates_retrieved"])


left, right = st.columns([1, 2], gap="large")

with left:
    st.subheader(t("step1"))
    linked = st.query_params.get("adv")  # deep link, e.g. ?adv=ADV-024
    adv_id = st.selectbox("Advertiser", list(advertisers), index=list(advertisers).index(linked) if linked in advertisers else 0,
                          format_func=lambda i: f"{i} · {advertisers[i]['name']}", label_visibility="collapsed")
    adv = advertisers[adv_id]
    camp = adv["campaign"]
    cur = adv["currency"]
    st.caption(t("scenario") + i18n["scenarios"].get(adv_id, adv["edge_case"]))
    st.markdown(f"**{t('account')}**")
    st.table({
        t("region"): f"{adv['region']} / {cur}",
        t("created"): adv["account_created"],
        t("status_opt_in"): val(adv["account_status_at_enrollment"]),
        t("segment"): val(adv["segment"]),
        t("invited"): yes_no(adv["invited"]),
        t("cap"): f"{adv['campaigns_under_offer']} / {adv['campaign_cap']}",
        t("payment"): val(adv["payment_status"]),
        t("prior"): "; ".join(f"{c['program']} {c['amount']}" for c in adv["prior_credits"]) or t("none"),
    })
    st.markdown(f"**{t('campaign')}**")
    st.table({
        t("placed"): yes_no(camp["placed_under_offer"]),
        t("enrolment"): camp["enrollment_date"],
        t("period"): f"{t('days', n=camp['trial_period_days'])} / {t('days', n=camp['scheduled_days'])}",
        t("all_day"): yes_no(camp["dayparting_all_day"]),
        t("rec_objective"): yes_no(camp["recommended_settings"]),
        t("rec_all"): yes_no(camp["followed_recommendations"]),
        t("pixel"): t("pixel_used", n=camp["pixel_events"]) if camp["uses_pixel"] else t("pixel_unused"),
        t("budget"): f"{money(camp['daily_budget'], cur)} / {money(camp['minimum_daily_budget'], cur)}",
        t("results"): t("results_value", actual=camp["actual_results"], target=camp["target_results"], kind=val(camp["result_type"])),
        t("spend"): f"{money(camp['actual_spend'], cur)} / {money(camp['minimum_daily_budget'] * camp['trial_period_days'], cur)}",
        t("events"): "; ".join(f"{e['date']} {val(e['type'])}" for e in adv["events"]) or t("none"),
    })

with right:
    st.subheader(t("step2"))
    st.caption(t("answer_languages", n=len(locales)))
    english_samples = load_i18n("en")["samples"]
    samples = i18n["samples"] + ([] if i18n["samples"] == english_samples else english_samples)
    sample = st.selectbox(t("samples"), [t("own")] + samples)
    question = st.text_input(t("question"), value="" if sample == t("own") else sample, max_chars=MAX_QUESTION_CHARS)

    used = st.session_state.setdefault("llm_calls", 0)
    use_llm = llm.llm_available() and used < MAX_LLM_QUESTIONS
    if not llm.llm_available():
        st.info(t("no_key") + (" " + t("offline_lang") if ui not in REVIEWED_LOCALES else ""))
    elif not use_llm:
        st.warning(t("limit"))

    if st.button(t("ask"), type="primary") and question.strip():
        with st.spinner(t("checking")):
            out = answer_question(question.strip(), adv_id, use_llm=use_llm, ui_locale=ui, display_currency=display_currency)
        if use_llm:
            st.session_state["llm_calls"] += 1

        st.subheader(t("step3"))
        if out["refused"]:
            st.warning(out["text"])
        else:
            st.markdown(out["text"].replace("\n", "  \n"))
            if out["text_language"] != out["language"]:
                st.caption(t("fallback_en"))
            res = out["result"]
            st.markdown(f"**{t('status')}:** {val(res['status'])}")   # full width: status names are long in some languages
            b, c = st.columns(2)
            b.metric(t("credit"), t("unknown") if res["credit_amount"] is None else money(res["credit_amount"], res["currency"]))
            if res["credit_amount"]:
                converted = approx(res["credit_amount"], res["currency"])
                if converted:
                    b.caption(converted)
            due_statuses = ("trial_in_progress", "credit_pending", "credit_overdue", "credit_issued")
            c.metric(t("due"), res["expected_issue_by"] if res["status"] in due_statuses else t("na"))

            st.markdown(t("cited"))
            if ui not in ("en", "en-GB"):
                st.caption(t("clauses_note"))
            for clause in out["cited_clauses"]:
                with st.expander(f"{clause['id']} · {clause['title']}"):
                    st.write(clause["text"])

        with st.expander(t("how")):
            st.write(t(
                "how_text",
                intent=val(out["intent"]),
                lang=locales[out["language"]]["label"],
                router=t("router_llm") if out["mode"] == "llm" else t("router_kw"),
                wording=t("wording_llm") if out["wording"] == "llm" else t("wording_template"),
            ))
            for note in out["notes"]:
                st.write(t("note") + note)
            st.json(out["result"], expanded=False)
