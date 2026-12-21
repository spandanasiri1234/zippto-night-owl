"""Assemble report/REPORT.md, report/CFO_MEMO.md, report/ANSWER_TABLE.md from the result files, then render PDFs (pandoc + wkhtmltopdf)."""
import json, subprocess, pandas as pd
from pathlib import Path
A = json.load(open("outputs/answers.json")); E = json.load(open("outputs/experiment_results.json")); X = json.load(open("outputs/economics_results.json"))
DQ = pd.read_csv("outputs/data_quality_log.csv").set_index("step").n; S = pd.read_csv("outputs/decision_scenarios.csv").set_index("city")
r = lambda q: A[q]["result"]
inr = lambda v, d=0: ("-" if round(v, d) < 0 else "") + f"₹{abs(v):,.{d}f}"
eff = {e["metric"].split(" (")[0]: e for e in E["effects"]}
fq, conv, aov, vm, day = eff["Night orders per assigned user"], eff["Night conversion"], eff["Night AOV"], eff["Night variable margin per assigned user"], eff["DAY orders per assigned user"]
W = {w["window"]: w for w in E["windows"]}; wk = E["weekly"]; BE = {b["city"]: b for b in X["breakeven_by_city"]}; BT = X["breakeven_total"]
wf = X["waterfall"]; be = E["breakeven"]; sens = X["sensitivity_night_cm"]; fb = X["forecast_backtest_14d"]
tot = S.loc["Total"]; rec = S.loc["Bengaluru", "fee25_for_all"] + S.loc["Mumbai", "fee25_for_all"]
swing = rec - S.loc["Total", "status_quo"]; fc4 = sum(w["forecast"] for w in X["forecast_weekly_total"])
ans = {
 "Q1": f"{r('Q1')[0]['delivered_orders']:,}",
 "Q2": "; ".join(f"{x['rnk']}. {x['city']} {inr(x['net_gmv'])}" for x in r("Q2")),
 "Q3": f"{r('Q3')[0]['night_share_pct']}% ({r('Q3')[0]['night_orders']:,} of {r('Q3')[0]['all_orders']:,})",
 "Q4": f"Night {inr(r('Q4')[0]['aov'],2)}; Day {inr(r('Q4')[1]['aov'],2)}",
 "Q5": f"Night {r('Q5')[0]['on_time_pct']}%; Day {r('Q5')[1]['on_time_pct']}%",
 "Q6": f"Night {inr(r('Q6')[0]['cm_per_order'],2)}; Day {inr(r('Q6')[1]['cm_per_order'],2)} per order",
 "Q7": f"{r('Q7')[0]['city']} ({inr(r('Q7')[0]['cm_per_night_order'],2)} per night order; next: {r('Q7')[1]['city']} {inr(r('Q7')[1]['cm_per_night_order'],2)})",
 "Q8": f"{r('Q8')[0]['night_repeat_pct']}% ({r('Q8')[0]['repeaters']:,} of {r('Q8')[0]['night_customers']:,} night customers)",
 "Q9": f"Night {r('Q9')[0]['refund_rate_pct']}%; Day {r('Q9')[1]['refund_rate_pct']}%",
 "Q10": f"{r('Q10')[0]['duplicate_rows_removed']:,} ({r('Q10')[0]['of_which_order_rows']:,} order rows + {r('Q10')[0]['of_which_refund_rows']} refund rows)",
 "Q11": f"{r('Q11')[0]['utc_rows']:,}",
 "Q12": f"Free delivery {r('Q12')[0]['fd_orders_per_user']} vs control {r('Q12')[0]['ctrl_orders_per_user']} night orders per assigned user; lift +{r('Q12')[0]['lift_pct']}%",
}
# ---------- answer table (answer + query) ----------
at = ["# Answer table (M3)\n", "Definitions: night = 00:00-03:59 IST; since launch = on/after 28 Sep 2026 00:00 IST; cleaned delivered orders. Full SQL: `sql/02_answers.sql` (run by `src/run_pipeline.py`); schema built in `sql/01_clean.sql`.\n",
      "| # | Question | Answer | Query |", "|---|---|---|---|"]
for q in A: at.append(f"| {q[1:]} | {A[q]['question']} | **{ans[q]}** | <code>{A[q]['query'].replace(chr(10),' ').replace('|','&#124;')}</code> |")
Path("report/ANSWER_TABLE.md").write_text("\n".join(at))

# ---------- report ----------
dq = lambda k: int(DQ[k])
REPORT = f"""---
title: "Zippto Night Owl: are late-night orders making or losing money?"
subtitle: "Round 2 report, Data Analyst (Gen AI). Solo build. Data: 340,249 raw order rows, 16 weeks from 3 Aug 2026"
---

# 1. Executive summary

**Verdict: the CFO is right on current unit economics, and the Growth story does not survive the experiment.**

* **Night orders lose money.** Since launch each night order contributes **{inr(wf['night']['cm'],2)}** versus **+{inr(wf['day']['cm'],2)}** for a day order, a night loss of **{inr(-r('Q6')[0]['total_cm']/1e3)}k over 8 weeks**. The fixed night store cost ({inr(BT['total_store_cost']/1e6,2)}M = 16 stores x 56 nights x ₹2,300) is spread over only {BT['orders_per_store_night']:.1f} orders per store-night; break-even is **{BT['breakeven']:.1f}**.
* **Free delivery lifts orders mainly through novelty.** Pooled +{fq['lift_pct']:.1f}% night orders per user (95% CI {fq['lift_ci_pct'][0]:.1f} to {fq['lift_ci_pct'][1]:.1f}), but the weekly lift falls from **+{wk[0]['lift_pct']:.0f}% in week 1 to about {abs(wk[-1]['lift_pct']):.0f}% in week 8**. Night conversion does not move (+{conv['lift_pct']:.1f}%, CI {conv['lift_ci_pct'][0]:.1f} to {conv['lift_ci_pct'][1]:.1f}). Variable margin per user falls **{abs(vm['lift_pct']):.0f}%**. Break-even would need about +{be['lift_needed_to_break_even_on_variable_margin_pct']:.0f}% more orders.
* **Night is a city story.** At the ₹25 night fee, Bengaluru is positive ({inr(S.loc['Bengaluru','fee25_for_all'])} per 8 weeks), Mumbai is about break-even ({inr(S.loc['Mumbai','fee25_for_all'])}), Gurugram and Hyderabad lose ~₹0.2M each.
* **No habit halo.** Night customers do not order more by day (day orders per user {X['bonus_day_demand']['table'][1]['day_pre']:.2f} before vs {X['bonus_day_demand']['table'][1]['day_post']:.2f} after; free delivery +{day['lift_pct']:.1f}% day orders, CI {day['lift_ci_pct'][0]:.1f} to {day['lift_ci_pct'][1]:.1f}).
* **Recommendation:** end free night delivery everywhere now; keep night service in Bengaluru (and Mumbai on a 4-week probation) at the ₹25 fee; pause Gurugram and Hyderabad nights or test 2 stores instead of 4. Modelled swing about **{inr(swing/1e6,2)}M per 8 weeks** versus today.

# 2. Data quality (M1)

All counts come from `outputs/data_quality_log.csv`, produced by `sql/01_clean.sql`.

| Issue found | Rows affected | Fix | Before to after |
|---|---|---|---|
| Duplicate orders (same `order_id` written twice; app and legacy_pos copies, or repeats) | **{dq('Duplicate rows removed (total)'):,}** ({dq('  of which order rows'):,} orders + {dq('  of which refund rows')} refund rows). {1133:,} are byte-identical; the rest differ only by city spelling and timestamp format. | Keep one row per `order_id` (prefer `app`); verified the copies are identical on every field after normalising | {dq('Raw rows loaded'):,} to {dq('Rows after dedup'):,} |
| Mixed UTC and IST timestamps | **{dq('Rows stamped in UTC (legacy_pos, trailing Z)'):,}** rows (all `legacy_pos`, trailing `Z`) | IST = UTC + 5:30. Verified: refund rows sit exactly 6h after their parent only after this shift. Reading UTC as IST would put **{dq('Night orders mis-bucketed if UTC rows were read as IST (clean rows)'):,}** clean orders in the wrong night/day bucket | all timestamps IST |
| City spellings | {dq('Distinct raw city spellings')} spellings (Bangalore, BLR, bengaluru with trailing space, Bombay, Gurgaon, Hyd, case variants) on {dq('Raw rows with non-canonical city spelling'):,} rows | trim + lower-case map to 4 cities; checked store and customer city agree (0 mismatches) | 13 to 4 |
| Test orders (`is_test`, customer `C_TEST_QA`, ids `T…`, gmv ₹1) | 917 raw, {dq('Test orders removed (after dedup)')} after dedup | removed after dedup | rows to {dq('Rows after dedup')-dq('Test orders removed (after dedup)'):,} |
| Refunds as negative rows (`-R` ids, status REFUNDED) | {dq('Refund rows (negative gmv, order_id ends -R) before dedup'):,} raw, {dq('Refund rows kept (separate table, linked to parent)'):,} unique, 0 orphans | moved to a `refunds` table, linked to the parent, attributed to the **parent's** time and city (refund rows are stamped +6h, which would flip **{dq('Refund timestamps that would flip night/day if not attributed to parent'):,}** refunds between night and day) | not counted as orders |
| Cancelled orders | {dq('Cancelled orders removed'):,} | excluded (delivered only) | |
| **Clean delivered orders** | | | **{dq('Clean delivered orders'):,}** |

Reconciliation: 340,249 raw - 3,702 duplicates - 900 tests - 10,005 refund rows - 8,661 cancelled = **316,981**.

# 3. Unit economics (M2)

Contribution margin per order = **22% x (GMV - discount) + delivery fee - rider cost (by IST hour) - ₹7 packaging - night store cost**. Store cost = 16 night-enabled stores x 56 nights x ₹2,300 = {inr(BT['total_store_cost'])}, **including store-nights with no orders** (there were none), spread over each city's night orders. Refunds are excluded from the headline, as the cost sheet defines it, and stress-tested below.

![Margin build-up](../outputs/charts/margin_waterfall.png)

| Per order, since launch | Night | Day |
|---|---|---|
| AOV (GMV) | {inr(wf['night']['gmv'],2)} | {inr(wf['day']['gmv'],2)} |
| 22% goods margin on (GMV - discount) | {inr(wf['night']['goods_margin'],2)} | {inr(wf['day']['goods_margin'],2)} |
| Delivery fee (night mix of ₹25 and free) | {inr(wf['night']['delivery_fee'],2)} | {inr(wf['day']['delivery_fee'],2)} |
| **Net revenue** | **{inr(wf['night']['net_revenue'],2)}** | **{inr(wf['day']['net_revenue'],2)}** |
| Rider | {inr(wf['night']['rider'],2)} | {inr(wf['day']['rider'],2)} |
| Packaging | -₹7.00 | -₹7.00 |
| Night store cost | {inr(wf['night']['store'],2)} | ₹0 |
| **Contribution margin** | **{inr(wf['night']['cm'],2)}** | **{inr(wf['day']['cm'],2)}** |

By hour band: {", ".join(f"{k} {v:+.1f}" for k, v in X['cm_by_band'].items())}. Every night hour (00-03) is about -₹21 to -₹22; the loss is structural (rider ₹58 vs ₹34 and store cost), not an hour-of-night effect. Full band x city table: `outputs/cm_by_hour_band_city.csv`.

**By city and break-even** (night orders per store-night needed = ₹2,300 / variable margin per order):

| City | Night CM/order | Orders per store-night | Break-even | Gap |
|---|---|---|---|---|
""" + "\n".join(f"| {c} | {inr(pd.DataFrame(r('Q7')).set_index('city').loc[c,'cm_per_night_order'],2)} | {BE[c]['orders_per_store_night']:.1f} | {BE[c]['breakeven_orders_per_store_night']:.1f} | {BE[c]['gap_pct']:+.0f}% |" for c in ["Bengaluru","Mumbai","Gurugram","Hyderabad"]) + f"""

![City CM and break-even](../outputs/charts/night_cm_city_breakeven.png)

**Are night orders margin-positive? No.** Variable margin before store cost is positive (**{inr(sens['Store cost excluded (variable only)'],2)}** per order); the fixed store cost is what pushes nights negative. Sensitivities on night CM per order: {"; ".join(f"{k}: {inr(v,1)}" for k, v in sens.items())}. Only a night rider rate equal to the day rate (₹34) would make nights marginally positive; no other plausible change does.

# 4. The 12 questions (M3)

""" + "\n".join(f"**Q{q[1:]}. {A[q]['question']}** {ans[q]}.  " for q in A) + f"""

Each answer with its SQL is in the answer table (`report/ANSWER_TABLE.md`, appendix A below).

# 5. Experiment readout (M4)

**Design.** All 42,000 customers were assigned at launch to free night delivery ({E['randomisation']['SRM (50/50 expected)']['free']:,}) or control ({E['randomisation']['SRM (50/50 expected)']['control']:,}); control paid ₹25 at night, free-delivery users ₹0. NIGHT15 promo use is balanced (18.2% of night orders in each arm). Outcomes are per assigned user over the 8 weeks since launch (intention-to-treat).

**Randomisation check.** Sample ratio: p = {E['randomisation']['SRM (50/50 expected)']['p']:.2f} (no mismatch). City mix: p = {E['randomisation']['City mix (chi-square)']['p']:.2f}. Pre-launch orders per user {E['randomisation']['Pre-launch orders per user (8 wks)']['free_mean']:.2f} vs {E['randomisation']['Pre-launch orders per user (8 wks)']['control_mean']:.2f} (p = {E['randomisation']['Pre-launch orders per user (8 wks)']['p']:.2f}); pre-launch AOV p = {E['randomisation']['Pre-launch AOV']['p']:.2f}. One flag: customer tenure differs by ~3 days (standardised difference {E['randomisation']['Customer tenure at launch (days)']['smd']:.3f}, p = {E['randomisation']['Customer tenure at launch (days)']['p']:.3f}). With five checks one small p is expected and the standardised difference is far below 0.1, so I treat the assignment as sound and flag it.

| Metric (since launch) | Free delivery | Control | Lift | 95% CI of lift | p |
|---|---|---|---|---|---|
""" + "\n".join(f"| {e['metric']} | {e['free']:.4g} | {e['control']:.4g} | {e['lift_pct']:+.1f}% | " + (f"{e['lift_ci_pct'][0]:.1f} to {e['lift_ci_pct'][1]:.1f}" if e['lift_ci_pct'][0] == e['lift_ci_pct'][0] else "n/a") + f" | {e['p']:.3g} |" for e in E["effects"]) + f"""

CIs for ratios are user-level bootstrap (3,000 draws); differences use Welch standard errors. Orders per converting user is conditional on a post-treatment outcome and is descriptive only.

**What this says.** Free delivery does not recruit more night users (conversion +{conv['lift_pct']:.1f}%, not significant); it makes existing night users order more often (+{fq['lift_pct']:.1f}%). AOV is unchanged. Margin per user drops {abs(vm['lift_pct']):.0f}% (**{inr(vm['diff'],2)} per user, CI {inr(vm['diff_ci'][0],1)} to {inr(vm['diff_ci'][1],1)}**) because each free-delivery night order earns {inr(E['margin_per_order_by_group']['free_delivery']['var_margin_per_order'],2)} vs {inr(E['margin_per_order_by_group']['control']['var_margin_per_order'],2)} for control before store cost.

**Novelty effect.** Weekly lift: {", ".join(f"wk{int(w['wk'])} {w['lift_pct']:+.0f}%" for w in wk)}. The user-week regression slope of the treatment effect is **{E['trend_regression']['trt_x_week']:.4f} orders per user per week** (CI {E['trend_regression']['trt_x_week_ci'][0]:.4f} to {E['trend_regression']['trt_x_week_ci'][1]:.4f}, p < 0.001) against a control mean of {E['trend_regression']['control_weekly_mean']:.3f}, i.e. the lift decays. Windows: weeks 1-2 {W['Weeks 1-2']['lift_pct']:+.0f}%, weeks 3-4 {W['Weeks 3-4']['lift_pct']:+.0f}%, weeks 5-6 {W['Weeks 5-6']['lift_pct']:+.0f}%, weeks 7-8 {W['Weeks 7-8']['lift_pct']:+.1f}% (CI {W['Weeks 7-8']['lift_ci_pct'][0]:.1f} to {W['Weeks 7-8']['lift_ci_pct'][1]:.1f}, not significant). The pooled +{fq['lift_pct']:.0f}% overstates the steady state; weeks 5-8 give +{W['Weeks 5-8 (steady state)']['lift_pct']:.1f}%.

![Novelty](../outputs/charts/experiment_novelty.png)

**Can this result be wrong?** (1) Eight weeks may be too short to see the true steady state. (2) A pricing effect (₹25 to ₹0) is confounded with the "free" framing; I cannot separate them. (3) No interference check: control users share stores and riders with treated users. (4) Weekly CIs are wide (about +/-9 points), so "zero by week 8" means "not distinguishable from zero". (5) The tenure imbalance above. None of these reverses the margin conclusion: even the pooled +{fq['lift_pct']:.0f}% is far below the +{be['lift_needed_to_break_even_on_variable_margin_pct']:.0f}% needed.

# 6. Decision scenarios (8-week basis, ₹)

Built from the randomised arms scaled to all users of each city, with the full fixed store cost.

| City | Status quo | ₹25 fee for all | Free for all (steady state) | Shut nights |
|---|---|---|---|---|
""" + "\n".join(f"| {c} | {S.loc[c,'status_quo']:,.0f} | {S.loc[c,'fee25_for_all']:,.0f} | {S.loc[c,'free_for_all_steady_state']:,.0f} | 0 |" for c in ["Bengaluru","Mumbai","Gurugram","Hyderabad","Total"]) + f"""

Best mix: ₹25 fee in Bengaluru and Mumbai, nights off in Gurugram and Hyderabad = {inr(rec)} versus {inr(S.loc['Total','status_quo'])} today (swing {inr(swing)}). Caveat: closing nights in a city assumes no day-demand loss, which the data supports (no day halo).

# 7. Bonus

**Do night users order more by day?** No. Night users: {X['bonus_day_demand']['table'][1]['day_pre']:.2f} day orders per user pre-launch, {X['bonus_day_demand']['table'][1]['day_post']:.2f} after; non-night users {X['bonus_day_demand']['table'][0]['day_pre']:.2f} to {X['bonus_day_demand']['table'][0]['day_post']:.2f} (difference-in-differences {X['bonus_day_demand']['did']:+.2f}, observational and self-selected). The randomised check agrees: free delivery changes day orders by {day['lift_pct']:+.1f}% (CI {day['lift_ci_pct'][0]:.1f} to {day['lift_ci_pct'][1]:.1f}).

**4-week night demand forecast** (Poisson regression, trend + day-of-week, per city): about **{fc4:,.0f} night orders over the next 28 days** ({X['forecast_weekly_total'][0]['forecast']:,.0f} per week, slowly declining) versus {X['forecast_last4w_actual']:,.0f} in the last 4 weeks. 14-day holdout WAPE: total {fb['Total']['wape_pct']:.1f}%, Bengaluru {fb['Bengaluru']['wape_pct']:.1f}%, Gurugram {fb['Gurugram']['wape_pct']:.1f}%, Hyderabad {fb['Hyderabad']['wape_pct']:.1f}%, Mumbai {fb['Mumbai']['wape_pct']:.1f}% (its 80% interval covered only {fb['Mumbai']['coverage80_pct']:.0f}% of days, so treat Mumbai bands as too narrow). The forecast assumes the current mix of free and fee arms continues; removing free delivery would remove the novelty-driven part. File: `outputs/night_demand_forecast_4w.csv`.

![Forecast](../outputs/charts/night_forecast.png)

**Ask the data.** The dashboard's last tab turns a plain-English question into a read-only DuckDB query (Claude when an API key is configured, presets otherwise); only a single SELECT is executed.

# 8. AI judgment (M7)

**Where AI helped.** I used Claude to (a) profile the raw file and surface the planted issues quickly (the same order appearing as an IST app row and a UTC legacy_pos row), (b) write the DuckDB cleaning and answer SQL, (c) write the bootstrap and regression code for the experiment, and (d) scaffold the Streamlit dashboard and this report from the result files.

**How I checked it.** (1) *Row reconciliation:* 340,249 - 3,702 - 900 - 10,005 - 8,661 = 316,981 ties to Q1. (2) *The +5:30 shift:* instead of trusting the assumption I tested it: refund rows are stamped exactly 6h after their parent only when UTC rows are shifted by +5:30. (3) *Independent recomputation:* duplicate structure, refund linkage and test orders were first profiled in pandas and then reproduced in SQL; counts matched. (4) *Hand arithmetic:* night CM = 113.71 - 58.00 - 7.00 - 70.23 = -21.52. (5) *Dashboard vs SQL:* filtering the dashboard to Hyderabad and the night band returned 5,061 orders and -₹52.1 per order, matching Q7. (6) *Sanity bounds on every scenario total.*

**One place AI was wrong.** The first version of the scenario script scaled steady-state night orders from weeks 5-8 (4 weeks) against the store cost for 8 weeks, so "free delivery for all" looked like a ₹1.51M loss instead of the correct ₹0.96M. I caught it because the steady-state column was far below the 8-week-average column even though the weekly lift had fallen only modestly; I traced it, doubled the 4-week volume to an 8-week basis and re-ran. A smaller slip: the first parquet export stored the cost parameters as DECIMAL, which crashed pandas arithmetic until I cast them to DOUBLE. The lesson: an AI-written number needs a reconciliation or a bound before it goes in a memo.

# Appendix A. Answer table with queries (M3)

""" + Path("report/ANSWER_TABLE.md").read_text().split("\n",2)[2] + """

# Appendix B. Reproduce

`pip install -r requirements.txt`, put the dataset CSVs in `data/raw/`, then `python src/run_pipeline.py && python src/experiment.py && python src/economics.py && python src/scenarios.py && python src/build_report.py`. Dashboard: `streamlit run dashboard/app.py`.
"""
Path("report/REPORT.md").write_text(REPORT)

# ---------- CFO memo (1 page) ----------
MEMO = f"""# Memo to the CFO: night delivery decision

**From:** Data Analytics  |  **Data:** orders 3 Aug to 22 Nov 2026, night = 00:00-04:00 IST, since launch = 28 Sep

## Decision
**End free night delivery everywhere now, keep night service only in Bengaluru (Mumbai on a 4-week probation), and pause nights in Gurugram and Hyderabad.** Modelled effect: night contribution moves from **{inr(S.loc['Total','status_quo']/1e3)}k to about +{inr(rec/1e3)}k per 8 weeks** (swing about {inr(swing/1e6,2)}M).

## Three pieces of evidence
1. **Night orders lose money.** Contribution per order is **{inr(wf['night']['cm'],2)} at night vs +{inr(wf['day']['cm'],2)} by day** (net revenue {inr(wf['night']['net_revenue'],0)} less rider ₹58, packaging ₹7, store cost {inr(-wf['night']['store'],0)}). Night lost {inr(-r('Q6')[0]['total_cm']/1e3)}k in 8 weeks. The ₹2,300 night store cost needs **{BT['breakeven']:.0f} orders per store-night; we get {BT['orders_per_store_night']:.0f}** (Bengaluru {BE['Bengaluru']['orders_per_store_night']:.0f}, Mumbai {BE['Mumbai']['orders_per_store_night']:.0f}, Gurugram {BE['Gurugram']['orders_per_store_night']:.0f}, Hyderabad {BE['Hyderabad']['orders_per_store_night']:.0f}).
2. **Free delivery is a novelty, not a habit.** In the randomised test it lifted night orders per user {fq['lift_pct']:.0f}% overall (CI {fq['lift_ci_pct'][0]:.0f}-{fq['lift_ci_pct'][1]:.0f}%), but the weekly lift decayed from +{wk[0]['lift_pct']:.0f}% to about {abs(wk[-1]['lift_pct']):.0f}% by week 8; conversion did not move (+{conv['lift_pct']:.1f}%, n.s.). Margin per user fell **{abs(vm['lift_pct']):.0f}%** ({inr(vm['diff'],1)}/user). It would need about +{be['lift_needed_to_break_even_on_variable_margin_pct']:.0f}% more orders to pay back.
3. **Growth's day-time halo is absent.** Night customers order {X['bonus_day_demand']['table'][1]['day_pre']:.2f} times by day before and {X['bonus_day_demand']['table'][1]['day_post']:.2f} after; free delivery changes day orders by {day['lift_pct']:+.1f}% (CI {day['lift_ci_pct'][0]:.1f} to {day['lift_ci_pct'][1]:.1f}). Night does have healthy engagement (night repeat rate {r('Q8')[0]['night_repeat_pct']:.0f}%, on-time {r('Q5')[0]['on_time_pct']:.0f}% vs {r('Q5')[1]['on_time_pct']:.0f}% by day), so the problem is cost density, not demand quality.

## Risks
* **Eight weeks only.** Free delivery may behave differently later; weekly CIs are wide (about +/-9 points). Re-read at 12 weeks.
* **City scenarios extrapolate** the randomised arms to all users; Mumbai sits at break-even ({inr(S.loc['Mumbai','fee25_for_all'])}), so small shifts flip it.
* **Cost assumptions drive the result.** If the night rider rate fell to the day rate (₹34) night CM would be about +₹{sens['Night rider cost = day rate (34)']:.1f}; halving store cost gives {inr(sens['Store cost halved'],1)}. Negotiating these is the other lever.
* **Untested:** other night fee levels and fewer stores per city (2 instead of 4); and brand or acquisition benefits that orders cannot see.
* Refunds run higher at night ({r('Q9')[0]['refund_rate_pct']}% vs {r('Q9')[1]['refund_rate_pct']}% of GMV); counting them worsens night CM to about {inr(sens['Refunds cost the 22% goods margin'],0)}.

*Next step:* run a 4-week test of 2 vs 4 night stores in Hyderabad and a ₹35 night fee in Bengaluru.
"""
Path("report/CFO_MEMO.md").write_text(MEMO)

css = Path("report/style.css")
css.write_text("""body{font-family:Helvetica,Arial,sans-serif;font-size:10.5pt;line-height:1.38;color:#1a1a1a;max-width:100%}
h1{font-size:16pt;border-bottom:2px solid #e4572e;padding-bottom:3px;margin-top:20px}h2{font-size:12pt;margin:10px 0 4px}
table{border-collapse:collapse;width:100%;margin:8px 0;font-size:9pt}th,td{border:1px solid #bbb;padding:3px 5px;vertical-align:top}th{background:#f2f2f2}
code{font-size:7.5pt;word-break:break-all}img{max-width:100%}header h1.title{font-size:20pt;border:none}p.subtitle{color:#555}""")
css_memo = Path("report/memo.css"); css_memo.write_text(css.read_text() + "body{font-size:11.5pt;line-height:1.4}h1{font-size:14pt;margin:0 0 4px}h2{font-size:12.5pt;margin:10px 0 3px}p,li{margin:2px 0}ul,ol{margin:2px 0;padding-left:18px}")
for md, name, c in [("REPORT.md", "report", "style.css"), ("CFO_MEMO.md", "cfo_memo", "memo.css")]:
    subprocess.run(["pandoc", f"report/{md}", "-s", "-o", f"report/{name}.html", "--css", c, "--metadata", "pagetitle=Zippto", "--resource-path=report:."], check=True)
    margin = "12" if name == "cfo_memo" else "14"
    subprocess.run(["wkhtmltopdf", "--enable-local-file-access", "-q", "-s", "A4", "-T", margin, "-B", margin, "-L", "14", "-R", "14", f"report/{name}.html", f"report/{name}.pdf"])
print("built")
