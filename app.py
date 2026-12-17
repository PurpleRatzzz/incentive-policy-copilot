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

SAMPLES = {
    "en": [
        "Why wasn't I credited?",
        "How much ad credit will I get, and how is it calculated?",
        "When will my ad credit arrive?",
        "Can I still file a ticket about this?",
        "What's the weather in Singapore tomorrow?",
    ],
    "zh": [
        "为什么我没有收到广告赠款？",
        "我能拿到多少赠款？是怎么算出来的？",
        "我的赠款什么时候能到账？",
        "赠款可以转到我的另一个广告账户吗？",
        "新加坡明天天气怎么样？",
    ],
}

# ---------- interface text: English and Chinese ----------

TEXT = {
    "subtitle": ("", "激励政策助手"),
    "disclaimer": (
        "Personal project. Not affiliated with TikTok. Uses public policy text and synthetic advertiser data only. "
        "Policy: [{title}]({url}). Data frozen at {as_of}.",
        "个人项目，与 TikTok 无关。仅使用公开的政策文本和虚构的广告主数据。政策：[{title}]({url})。数据日期固定为 {as_of}。",
    ),
    "step1": ("1. Pick an advertiser", "1. 选择广告主"),
    "scenario": ("Demo scenario (synthetic account): ", "演示场景（虚构账户）："),
    "account": ("Account", "账户"),
    "campaign": ("Trial campaign", "试投计划"),
    "region": ("Region / currency", "地区 / 货币"),
    "created": ("Account created", "账户创建日期"),
    "status_opt_in": ("Status at opt-in", "加入活动时的账户状态"),
    "segment": ("Segment", "广告主类型"),
    "invited": ("Invited to offer", "是否受邀"),
    "cap": ("Campaigns under offer / cap", "活动下的计划数 / 上限"),
    "payment": ("Payment status", "付款状态"),
    "prior": ("Prior credits", "历史赠款"),
    "placed": ("Placed under the offer", "是否在活动下投放"),
    "enrolment": ("Enrolment date", "加入日期"),
    "period": ("Trial period / scheduled", "试投期 / 排期"),
    "days": ("{n} days", "{n} 天"),
    "all_day": ("All-day delivery", "是否全天投放"),
    "rec_objective": ("Recommended objective settings", "推广目标按推荐设置"),
    "rec_all": ("All interface recommendations", "采纳全部界面推荐"),
    "pixel": ("Pixel", "Pixel"),
    "pixel_used": ("used, {n} events sent", "已使用，回传 {n} 个事件"),
    "pixel_unused": ("not used", "未使用"),
    "budget": ("Daily budget / minimum", "日预算 / 最低日预算"),
    "results": ("Results", "成效"),
    "results_value": ("{actual} of {target} {kind}", "{actual} / {target}（{kind}）"),
    "spend": ("Spend / minimum spend", "实际消耗 / 最低消耗金额"),
    "events": ("Events", "事件"),
    "none": ("none", "无"),
    "yes": ("yes", "是"),
    "no": ("no", "否"),
    "step2": ("2. Ask a question (English or 中文)", "2. 提问（中文或 English）"),
    "samples": ("Sample questions", "示例问题"),
    "own": ("(type your own)", "（自己输入）"),
    "question": ("Question", "问题"),
    "no_key": (
        "No API key configured: running the no-LLM baseline (keyword routing, template wording).",
        "未配置 API key：当前使用无大模型的基线版本（关键词判断问题类型，模板措辞）。",
    ),
    "limit": (
        "Demo limit reached for this session: answers now use the no-LLM baseline.",
        "本次会话已达到演示上限：之后的回答使用无大模型的基线版本。",
    ),
    "ask": ("Ask", "提问"),
    "checking": ("Checking the rules...", "正在核对规则…"),
    "step3": ("3. Answer", "3. 回答"),
    "status": ("Status", "状态"),
    "credit": ("Credit", "赠款金额"),
    "unknown": ("not known yet", "尚未确定"),
    "due": ("Credit due by", "最晚到账日期"),
    "na": ("n/a", "不适用"),
    "cited": ("**Cited clauses**", "**引用的条款**"),
    "how": ("How this answer was produced", "这个回答是怎么得出的"),
    "how_text": (
        "Question understood as **{intent}** ({lang}), by {router}. Outcome computed by code. Wording: **{wording}**.",
        "问题被理解为 **{intent}**（{lang}），由{router}判断。结果由代码计算。措辞来源：**{wording}**。",
    ),
    "router_llm": ("the LLM", "大模型"),
    "router_kw": ("keyword rules", "关键词规则"),
    "wording_llm": ("LLM, passed the guard", "大模型（已通过校验）"),
    "wording_template": ("template", "模板"),
    "note": ("Note: ", "备注："),
}

# Values stored in the data, shown in Chinese when the page is in Chinese.
VALUES_ZH = {
    "good_standing": "良好", "restricted": "受限", "suspended": "已封停",
    "new_first_campaign": "新广告主（首个计划）", "new_first_traffic_campaign": "新广告主（首个访问量计划）",
    "selected_existing": "被选中的老广告主", "existing_not_selected": "未被选中的老广告主",
    "ok": "正常", "insufficient_balance": "余额不足", "failed": "付款失败",
    "paused_by_advertiser": "广告主暂停计划", "settings_changed": "修改广告设置", "content_removed": "内容被移除",
    "fraud_detected": "发现欺诈", "account_info_edited": "修改账户信息", "account_suspended": "账户被封停",
    "illegal_product": "推广内容违法", "delivery_suspended_advertiser": "投放暂停（广告主原因）",
    "reputation_suspension": "投放暂停（声誉风险）", "other_suspension": "投放暂停（其他非平台原因）",
    "conversions": "转化", "landing page views": "落地页浏览", "app installs": "应用安装", "lead form submissions": "表单提交",
    "not_eligible": "不符合条件", "disqualified": "资格已取消", "credit_revoked": "赠款已收回",
    "credit_issued_in_error": "赠款误发", "trial_in_progress": "试投进行中", "no_credit_target_met": "已达标，无赠款",
    "no_credit_below_threshold": "低于最低发放金额", "credit_issued": "已发放", "credit_pending": "待发放",
    "credit_overdue": "逾期未发",
    "eligibility": "资格", "amount": "金额", "timing": "时间", "appeal": "申诉", "usage": "使用限制",
    "revocation": "收回赠款", "guarantee": "效果保证", "amendment": "条款变更", "out_of_scope": "超出范围",
}

# ---------- language switch (also settable with ?lang=zh) ----------

title_col, lang_col = st.columns([4, 1])
with lang_col:
    choice = st.radio("Language / 语言", ["English", "中文"], horizontal=True,
                      index=1 if st.query_params.get("lang") == "zh" else 0)
ui = "zh" if choice == "中文" else "en"


def t(key: str, **kwargs) -> str:
    text = TEXT[key][1 if ui == "zh" else 0]
    return text.format(**kwargs) if kwargs else text


def val(value: str) -> str:
    """Show a stored value: translated in Chinese, underscores removed in English."""
    return VALUES_ZH.get(value, value.replace("_", " ")) if ui == "zh" else value.replace("_", " ")


def yes_no(flag: bool) -> str:
    return t("yes") if flag else t("no")


dataset = load_dataset()
advertisers = {a["id"]: a for a in dataset["advertisers"]}

with title_col:
    st.title("Incentive Policy Copilot")
    if t("subtitle"):
        st.subheader(t("subtitle"))
st.caption(t("disclaimer", title=load_rules()["policy_title"], url=load_rules()["source_url"], as_of=dataset["as_of"]))

left, right = st.columns([1, 2], gap="large")

with left:
    st.subheader(t("step1"))
    linked = st.query_params.get("adv")  # deep link, e.g. ?adv=ADV-024
    adv_id = st.selectbox("Advertiser", list(advertisers), index=list(advertisers).index(linked) if linked in advertisers else 0,
                          format_func=lambda i: f"{i} · {advertisers[i]['name']}", label_visibility="collapsed")
    adv = advertisers[adv_id]
    camp = adv["campaign"]
    cur = adv["currency"]
    st.caption(t("scenario") + (adv.get("edge_case_zh", adv["edge_case"]) if ui == "zh" else adv["edge_case"]))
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
    other = "en" if ui == "zh" else "zh"
    sample = st.selectbox(t("samples"), [t("own")] + SAMPLES[ui] + SAMPLES[other])
    question = st.text_input(t("question"), value="" if sample == t("own") else sample, max_chars=MAX_QUESTION_CHARS)

    used = st.session_state.setdefault("llm_calls", 0)
    use_llm = llm.llm_available() and used < MAX_LLM_QUESTIONS
    if not llm.llm_available():
        st.info(t("no_key"))
    elif not use_llm:
        st.warning(t("limit"))

    if st.button(t("ask"), type="primary") and question.strip():
        with st.spinner(t("checking")):
            out = answer_question(question.strip(), adv_id, use_llm=use_llm)
        if use_llm:
            st.session_state["llm_calls"] += 1

        st.subheader(t("step3"))
        if out["refused"]:
            st.warning(out["text"])
        else:
            st.markdown(out["text"].replace("\n", "  \n"))
            res = out["result"]
            a, b, c = st.columns(3)
            a.metric(t("status"), val(res["status"]))
            b.metric(t("credit"), t("unknown") if res["credit_amount"] is None else money(res["credit_amount"], res["currency"]))
            due_statuses = ("trial_in_progress", "credit_pending", "credit_overdue", "credit_issued")
            c.metric(t("due"), res["expected_issue_by"] if res["status"] in due_statuses else t("na"))

            st.markdown(t("cited"))
            for clause in out["cited_clauses"]:
                with st.expander(f"{clause['id']} · {clause['title']}"):
                    st.write(clause["text"])

        with st.expander(t("how")):
            st.write(t(
                "how_text",
                intent=val(out["intent"]),
                lang=out["language"],
                router=t("router_llm") if out["mode"] == "llm" else t("router_kw"),
                wording=t("wording_llm") if out["wording"] == "llm" else t("wording_template"),
            ))
            for note in out["notes"]:
                st.write(t("note") + note)
            st.json(out["result"], expanded=False)
