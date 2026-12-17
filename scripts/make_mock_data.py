"""Generate data/advertisers.json: 30 synthetic advertiser accounts.

Everything here is invented. Each account is built to hit one clause or edge case
of the policy; the `edge_case` field says which. The dataset is frozen at AS_OF so
that timing answers (pending, overdue, appeal window) are reproducible.
"""
import json
from pathlib import Path

AS_OF = "2026-12-16"
ROOT = Path(__file__).resolve().parent.parent

# Chinese version of each account's `edge_case` note, shown when the page is in Chinese.
EDGE_CASE_ZH = {
    1: "基准情况：未达标，赠款按时发放（C12、C24）。",
    2: "超额消耗：实际花了 540，但基准消耗金额以 350 的最低消耗金额为上限（C12）。赠款待发放。",
    3: "已达标（实际 112，目标 100），因此没有赠款（C3、C12）。",
    4: "数据日期当天试投仍在进行；审核截止日跨过周末（C23、C24）。",
    5: "新广告主，但从未受邀参加活动（C4、C6）。",
    6: "加入活动时账户处于受限状态（非良好状态）（C4）。",
    7: "老广告主，未被选中参加活动（C5）。",
    8: "被选中的老广告主，但这是第 3 个计划，上限为 2 个（C5）。",
    9: "推广目标和优化目标没有按推荐设置（C7）。",
    10: "使用了 Pixel，但试投期内没有回传任何事件（C8）。",
    11: "未使用 Pixel，因此 Pixel 规则不适用（C8）。投放不足：175 中只花了 150，基准消耗金额取实际的 150（C12）。",
    12: "计划排期只有 5 天，而试投期为 7 天（C9）。",
    13: "投放时段只设了晚间，不是全天（C9）。",
    14: "广告主在试投第 4 天暂停了计划（C9、C19）。",
    15: "日预算设为 300，低于 500 的最低要求（C10）。",
    16: "银行卡扣款失败；余额耗尽，投放在试投中途停止（C10、C19）。",
    17: "创建计划时关闭了推荐的自动预设（C11、C5）。",
    18: "试投第 3 天修改了预算（C14）。",
    19: "试投期结束之后才更换素材：不影响资格（C14）。申诉期正好在数据日期当天截止（C28）。",
    20: "试投期间广告素材因违规被移除（C15）。",
    21: "赠款发放后被发现欺诈：赠款被收回（C16、C22）。",
    22: "试投结束后、赠款发放之前修改了账户信息：资格被取消（C17）。",
    23: "成效为零，赠款等于全部基准消耗金额（C12）。赠款发放之后才修改账户信息：允许（C17）。",
    24: "符合条件，但试投结束 24 天后仍未收到赠款：已超过 2 周期限，7 天申诉期也已过（C24、C28）。",
    25: "只差 1 个成效达标；算出的赠款 0.006 低于 0.01 的最低发放金额（C25）。",
    26: "因声誉风险，投放被暂停（C20）。",
    27: "所推广的服务被认定违反当地借贷法规（C18）。",
    28: "广告主的店铺托管服务宕机后投放被暂停：不可归因于平台（C21）。",
    29: "已达标，但系统故障误发了 42.00 赠款，随后被收回（C27）。",
    30: "首个“访问量”计划；试投在数据日期前一天结束。审核和赠款都还在等待中，申诉期仍开放（C5、C23、C24、C28）。",
}


def acct(n, name, region, currency, edge_case, *, start="2026-11-30", created=None, days=7,
         target=50, actual=30, min_daily=20, daily=None, spend=None, events=None, credit=None,
         prior_credits=None, result_type="conversions", **over):
    campaign = {
        "enrollment_date": start,
        "placed_under_offer": True,
        "result_type": result_type,
        "trial_period_days": days,
        "target_results": target,
        "actual_results": actual,
        "minimum_daily_budget": min_daily,
        "daily_budget": daily if daily is not None else min_daily,
        "actual_spend": spend if spend is not None else min_daily * days,
        "recommended_settings": True,
        "uses_pixel": True,
        "pixel_events": 120,
        "scheduled_days": days,
        "dayparting_all_day": True,
        "followed_recommendations": True,
    }
    record = {
        "id": f"ADV-{n:03d}",
        "name": name,
        "region": region,
        "currency": currency,
        "account_created": created or start[:8] + "01",
        "account_status_at_enrollment": "good_standing",
        "segment": "new_first_campaign",
        "invited": True,
        "campaigns_under_offer": 1,
        "campaign_cap": 1,
        "payment_status": "ok",
        "prior_credits": prior_credits or [],
        "campaign": campaign,
        "events": events or [],
        "credit": credit,
        "edge_case": edge_case,
        "edge_case_zh": EDGE_CASE_ZH[n],
    }
    for key, value in over.items():
        if key in campaign:
            campaign[key] = value
        elif key in record:
            record[key] = value
        else:
            raise KeyError(key)
    return record


def ev(kind, date, note):
    return {"type": kind, "date": date, "note": note}


def issued(amount, date, revoked_date=None):
    return {"amount": amount, "issued_date": date, "revoked": revoked_date is not None, "revoked_date": revoked_date}


ACCOUNTS = [
    acct(1, "Luna Candle Co.", "US", "USD", "Baseline: missed target, credit issued on time (C12, C24).",
         start="2026-11-16", target=50, actual=30, min_daily=20, spend=138.50, credit=issued(55.40, "2026-11-30")),
    acct(2, "Peak Trail Gear", "US", "USD", "Overspend: spent 540 but Base Spend is capped at the 350 Minimum Spend Amount (C12). Credit pending.",
         target=40, actual=10, min_daily=50, daily=80, spend=540.00),
    acct(3, "Mellow Tea House", "GB", "GBP", "Target met (112 of 100), so no credit is due (C3, C12).",
         start="2026-11-23", target=100, actual=112, min_daily=30),
    acct(4, "Nordlicht Moebel", "DE", "EUR", "Trial still running on the as-of date; audit deadline skips a weekend (C23, C24).",
         start="2026-12-12", target=60, actual=22, min_daily=40, spend=190.00),
    acct(5, "Sakura Skincare", "JP", "JPY", "New advertiser but never invited to the offer (C4, C6).",
         invited=False, placed_under_offer=False, min_daily=3000),
    acct(6, "Rio Fitness", "BR", "BRL", "Account was restricted (not in good standing) at opt-in (C4).",
         account_status_at_enrollment="restricted", min_daily=100),
    acct(7, "Harbor Books", "AU", "AUD", "Existing advertiser, not selected for the offer (C5).",
         created="2024-03-12", segment="existing_not_selected",
         prior_credits=[{"program": "Welcome coupon 2024", "amount": 100.00, "date": "2024-04-02"}]),
    acct(8, "Volt Mobile Games", "SG", "SGD", "Selected existing advertiser, but this is campaign 3 against a cap of 2 (C5).",
         created="2025-01-20", segment="selected_existing", campaigns_under_offer=3, campaign_cap=2,
         prior_credits=[{"program": "New campaign rebate", "amount": 212.00, "date": "2026-09-18"},
                        {"program": "New campaign rebate", "amount": 95.50, "date": "2026-10-23"}]),
    acct(9, "Casa Verde Plants", "MX", "MXN", "Objective and optimization goal not set as recommended (C7).",
         recommended_settings=False, min_daily=400),
    acct(10, "Pixel Perfect Prints", "CA", "CAD", "Uses a pixel that sent zero events in the Trial Period (C8).",
         pixel_events=0),
    acct(11, "Bloom Florist", "FR", "EUR", "No pixel used, so the pixel rule does not apply (C8). Under-delivery: spent 150 of 175, Base Spend is the actual 150 (C12).",
         uses_pixel=False, pixel_events=0, result_type="landing page views", target=80, actual=60, min_daily=25, spend=150.00),
    acct(12, "Zen Yoga Studio", "US", "USD", "Campaign scheduled for 5 days against a 7-day Trial Period (C9).",
         scheduled_days=5, spend=100.00),
    acct(13, "Night Owl Coffee", "KR", "KRW", "Dayparting set to evenings only, not all day (C9).",
         dayparting_all_day=False, min_daily=30000),
    acct(14, "Swift Courier", "ID", "IDR", "Advertiser paused the campaign on day 4 of the trial (C9, C19).",
         min_daily=300000, spend=1200000, events=[ev("paused_by_advertiser", "2026-12-03", "Paused for 2 days by the advertiser.")]),
    acct(15, "Budget Bites", "PH", "PHP", "Daily budget 300 set below the 500 minimum (C10).",
         min_daily=500, daily=300, spend=2100),
    acct(16, "Coral Reef Divers", "TH", "THB", "Card payment failed; balance ran out and delivery stopped mid-trial (C10, C19).",
         min_daily=700, spend=2800, payment_status="insufficient_balance",
         events=[ev("delivery_suspended_advertiser", "2026-12-04", "Delivery stopped: insufficient account balance.")]),
    acct(17, "Minimal Home", "NL", "EUR", "Turned off the recommended automated presets at creation (C11, C5).",
         followed_recommendations=False),
    acct(18, "Atlas Language School", "ES", "EUR", "Changed the budget on day 3 of the trial (C14).",
         events=[ev("settings_changed", "2026-12-02", "Daily budget raised from 20 to 35.")]),
    acct(19, "Kiwi Outdoor", "NZ", "NZD", "Edited creatives AFTER the Trial Period ended: not disqualifying (C14). Appeal window closes exactly on the as-of date (C28).",
         start="2026-11-23", target=30, actual=12, min_daily=40,
         events=[ev("settings_changed", "2026-12-02", "Creative replaced after the trial ended.")],
         credit=issued(168.00, "2026-12-09")),
    acct(20, "Stellar Supplements", "US", "USD", "Ad creative removed for a policy breach during the trial (C15).",
         events=[ev("content_removed", "2026-12-03", "Creative removed: unsubstantiated health claim.")]),
    acct(21, "Lucky Spin Apps", "VN", "VND", "Credit issued, then fraud detected: credit revoked (C16, C22).",
         start="2026-11-09", target=200, actual=50, min_daily=1000000, result_type="app installs",
         events=[ev("fraud_detected", "2026-12-05", "Anti-cheating model flagged incentivised installs.")],
         credit=issued(5250000.00, "2026-11-24", revoked_date="2026-12-05")),
    acct(22, "Ember Grill", "US", "USD", "Edited account info after the trial ended but BEFORE credits were issued: disqualified (C17).",
         events=[ev("account_info_edited", "2026-12-09", "Business name and billing address changed.")]),
    acct(23, "Polar Tech", "SE", "SEK", "Zero results, so the credit equals the full Base Spend (C12). Account info edited AFTER issuance: allowed (C17).",
         start="2026-11-16", target=25, actual=0, min_daily=200,
         events=[ev("account_info_edited", "2026-12-10", "Contact email changed.")],
         credit=issued(1400.00, "2026-12-01")),
    acct(24, "Golden Hour Travel", "AE", "AED", "Eligible, but no credit 24 days after the trial: past the 2-week window, and the 7-day appeal window has also passed (C24, C28).",
         start="2026-11-16", target=20, actual=5, min_daily=100, spend=650.00, result_type="lead form submissions"),
    acct(25, "Tiny Tots Toys", "IT", "EUR", "Missed target by 1 result; computed credit 0.006 is below the 0.01 minimum (C25).",
         target=1000, actual=999, min_daily=1, spend=6.00, result_type="landing page views"),
    acct(26, "Blue Lagoon Spa", "TR", "TRY", "Delivery suspended for reputation risk (C20).",
         min_daily=600, events=[ev("reputation_suspension", "2026-12-04", "Suspended after widespread consumer complaints.")]),
    acct(27, "Rapid Loans Now", "IN", "INR", "Promoted service found to violate local lending law (C18).",
         min_daily=1500, events=[ev("illegal_product", "2026-12-08", "Unlicensed lending product.")]),
    acct(28, "Sunset Surf Shop", "PT", "EUR", "Delivery suspended after the advertiser's store host went down: not attributable to the platform (C21).",
         events=[ev("other_suspension", "2026-12-02", "Third-party store hosting outage.")]),
    acct(29, "Echo Audio", "US", "USD", "Target met, yet a 42.00 credit was issued by a system malfunction and then revoked (C27).",
         start="2026-11-16", target=50, actual=55, min_daily=20,
         credit=issued(42.00, "2026-12-01", revoked_date="2026-12-03")),
    acct(30, "Maple Dental", "CA", "CAD", "First Traffic campaign; trial ended the day before the as-of date. Audit and credit both still pending, appeal window open (C5, C23, C24, C28).",
         start="2026-12-09", segment="new_first_traffic_campaign", target=15, actual=9, min_daily=30, result_type="lead form submissions"),
]

if __name__ == "__main__":
    out = {"as_of": AS_OF, "note": "Synthetic data. No real advertiser is represented.", "advertisers": ACCOUNTS}
    path = ROOT / "data" / "advertisers.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(ACCOUNTS)} accounts to {path.relative_to(ROOT)}")
