---
title: "Zippto Night Owl: are late-night orders making or losing money?"
subtitle: "Round 2 report, Data Analyst (Gen AI). Solo build. Data: 340,249 raw order rows, 16 weeks from 3 Aug 2026"
---

# 1. Executive summary

**Verdict: the CFO is right on current unit economics, and the Growth story does not survive the experiment.**

* **Night orders lose money.** Since launch each night order contributes **-₹21.52** versus **+₹97.17** for a day order, a night loss of **₹632k over 8 weeks**. The fixed night store cost (₹2.06M = 16 stores x 56 nights x ₹2,300) is spread over only 32.7 orders per store-night; break-even is **47.2**.
* **Free delivery lifts orders mainly through novelty.** Pooled +14.9% night orders per user (95% CI 10.2 to 19.9), but the weekly lift falls from **+37% in week 1 to about 0% in week 8**. Night conversion does not move (+1.7%, CI -2.0 to 5.5). Variable margin per user falls **31%**. Break-even would need about +66% more orders.
* **Night is a city story.** At the ₹25 night fee, Bengaluru is positive (₹75,430 per 8 weeks), Mumbai is about break-even (-₹6,086), Gurugram and Hyderabad lose ~₹0.2M each.
* **No habit halo.** Night customers do not order more by day (day orders per user 3.45 before vs 3.44 after; free delivery +1.0% day orders, CI -0.7 to 2.6).
* **Recommendation:** end free night delivery everywhere now; keep night service in Bengaluru (and Mumbai on a 4-week probation) at the ₹25 fee; pause Gurugram and Hyderabad nights or test 2 stores instead of 4. Modelled swing about **₹0.70M per 8 weeks** versus today.

# 2. Data quality (M1)

All counts come from `outputs/data_quality_log.csv`, produced by `sql/01_clean.sql`.

| Issue found | Rows affected | Fix | Before to after |
|---|---|---|---|
| Duplicate orders (same `order_id` written twice; app and legacy_pos copies, or repeats) | **3,702** (3,579 orders + 123 refund rows). 1,133 are byte-identical; the rest differ only by city spelling and timestamp format. | Keep one row per `order_id` (prefer `app`); verified the copies are identical on every field after normalising | 340,249 to 336,547 |
| Mixed UTC and IST timestamps | **102,224** rows (all `legacy_pos`, trailing `Z`) | IST = UTC + 5:30. Verified: refund rows sit exactly 6h after their parent only after this shift. Reading UTC as IST would put **15,484** clean orders in the wrong night/day bucket | all timestamps IST |
| City spellings | 13 spellings (Bangalore, BLR, bengaluru with trailing space, Bombay, Gurgaon, Hyd, case variants) on 102,359 rows | trim + lower-case map to 4 cities; checked store and customer city agree (0 mismatches) | 13 to 4 |
| Test orders (`is_test`, customer `C_TEST_QA`, ids `T…`, gmv ₹1) | 917 raw, 900 after dedup | removed after dedup | rows to 335,647 |
| Refunds as negative rows (`-R` ids, status REFUNDED) | 10,128 raw, 10,005 unique, 0 orphans | moved to a `refunds` table, linked to the parent, attributed to the **parent's** time and city (refund rows are stamped +6h, which would flip **4,303** refunds between night and day) | not counted as orders |
| Cancelled orders | 8,661 | excluded (delivered only) | |
| **Clean delivered orders** | | | **316,981** |

Reconciliation: 340,249 raw - 3,702 duplicates - 900 tests - 10,005 refund rows - 8,661 cancelled = **316,981**.

# 3. Unit economics (M2)

Contribution margin per order = **22% x (GMV - discount) + delivery fee - rider cost (by IST hour) - ₹7 packaging - night store cost**. Store cost = 16 night-enabled stores x 56 nights x ₹2,300 = ₹2,060,800, **including store-nights with no orders** (there were none), spread over each city's night orders. Refunds are excluded from the headline, as the cost sheet defines it, and stress-tested below.

![Margin build-up](../outputs/charts/margin_waterfall.png)

| Per order, since launch | Night | Day |
|---|---|---|
| AOV (GMV) | ₹475.08 | ₹575.30 |
| 22% goods margin on (GMV - discount) | ₹102.13 | ₹123.99 |
| Delivery fee (night mix of ₹25 and free) | ₹11.58 | ₹15.00 |
| **Net revenue** | **₹113.71** | **₹138.99** |
| Rider | -₹58.00 | -₹34.81 |
| Packaging | -₹7.00 | -₹7.00 |
| Night store cost | -₹70.23 | ₹0 |
| **Contribution margin** | **-₹21.52** | **₹97.17** |

By hour band: Night 00-04 -21.5, Early 04-08 +98.4, Morning 08-12 +97.5, Afternoon 12-17 +98.9, Evening 17-22 +97.6, Late 22-24 +90.0. Every night hour (00-03) is about -₹21 to -₹22; the loss is structural (rider ₹58 vs ₹34 and store cost), not an hour-of-night effect. Full band x city table: `outputs/cm_by_hour_band_city.csv`.

**By city and break-even** (night orders per store-night needed = ₹2,300 / variable margin per order):

| City | Night CM/order | Orders per store-night | Break-even | Gap |
|---|---|---|---|---|
| Bengaluru | -₹1.77 | 45.0 | 46.6 | +4% |
| Mumbai | -₹9.41 | 40.1 | 47.9 | +20% |
| Gurugram | -₹50.65 | 23.4 | 48.2 | +106% |
| Hyderabad | -₹52.14 | 22.6 | 46.3 | +105% |

![City CM and break-even](../outputs/charts/night_cm_city_breakeven.png)

**Are night orders margin-positive? No.** Variable margin before store cost is positive (**₹48.71** per order); the fixed store cost is what pushes nights negative. Sensitivities on night CM per order: Headline (cost sheet definition): -₹21.5; Refunds cost the 22% goods margin: -₹24.4; Refunds returned in full (worst case): -₹34.4; Store cost excluded (variable only): ₹48.7; Store cost halved: ₹13.6; Night rider cost = day rate (34): ₹2.5; Free-delivery arm excluded (control only, fee 25): -₹8.3. Only a night rider rate equal to the day rate (₹34) would make nights marginally positive; no other plausible change does.

# 4. The 12 questions (M3)

**Q1. Delivered orders after cleaning (all 16 weeks)** 316,981.  
**Q2. Net GMV (GMV - refunds) by city since launch, ranked** 1. Bengaluru ₹32,123,772; 2. Mumbai ₹29,164,027; 3. Gurugram ₹17,017,373; 4. Hyderabad ₹16,815,853.  
**Q3. Share of orders since launch that are night orders (%)** 16.89% (29,343 of 173,726).  
**Q4. Average order value (GMV), night vs day, since launch** Night ₹475.08; Day ₹575.30.  
**Q5. On-time % (delivered_minutes <= promised_minutes), night vs day, since launch** Night 80.31%; Day 66.58%.  
**Q6. Contribution margin per order, night vs day, since launch** Night -₹21.52; Day ₹97.17 per order.  
**Q7. City with the most negative contribution margin per NIGHT order** Hyderabad (-₹52.14 per night order; next: Gurugram -₹50.65).  
**Q8. Night repeat rate = % of customers with a night order since launch who placed >= 2** 85.72% (7,687 of 8,968 night customers).  
**Q9. Refund rate (refunded GMV / GMV), night vs day, since launch** Night 2.72%; Day 1.81%.  
**Q10. Duplicate order rows removed (rows beyond the first per order_id, refund rows included)** 3,702 (3,579 order rows + 123 refund rows).  
**Q11. Raw rows whose timestamp is stamped in UTC (trailing 'Z', all legacy_pos)** 102,224.  
**Q12. Experiment: night orders per assigned user since launch, by group, and % lift** Free delivery 0.7467 vs control 0.6501 night orders per assigned user; lift +14.85%.  

Each answer with its SQL is in the answer table (`report/ANSWER_TABLE.md`, appendix A below).

# 5. Experiment readout (M4)

**Design.** All 42,000 customers were assigned at launch to free night delivery (21,098) or control (20,902); control paid ₹25 at night, free-delivery users ₹0. NIGHT15 promo use is balanced (18.2% of night orders in each arm). Outcomes are per assigned user over the 8 weeks since launch (intention-to-treat).

**Randomisation check.** Sample ratio: p = 0.34 (no mismatch). City mix: p = 0.49. Pre-launch orders per user 3.41 vs 3.41 (p = 0.83); pre-launch AOV p = 0.13. One flag: customer tenure differs by ~3 days (standardised difference -0.026, p = 0.009). With five checks one small p is expected and the standardised difference is far below 0.1, so I treat the assignment as sound and flag it.

| Metric (since launch) | Free delivery | Control | Lift | 95% CI of lift | p |
|---|---|---|---|---|---|
| Night orders per assigned user (frequency) | 0.7467 | 0.6501 | +14.9% | 10.2 to 19.9 | 1.66e-10 |
| Night conversion (share of users with >=1 night order) | 0.2153 | 0.2118 | +1.7% | -2.0 to 5.5 | 0.377 |
| Night orders per CONVERTING user (conditional, descriptive) | 3.469 | 3.07 | +13.0% | n/a | 2.17e-29 |
| Night AOV (GMV per order, user-clustered bootstrap) | 475.5 | 474.5 | +0.2% | -0.9 to 1.3 | 0.718 |
| Night variable margin per assigned user (INR; excl. fixed store cost) | 27.82 | 40.3 | -31.0% | -34.3 to -27.6 | 5.5e-48 |
| Night GMV per assigned user (INR) | 355.1 | 308.5 | +15.1% | 10.2 to 20.1 | 3.47e-10 |
| DAY orders per assigned user (spill-over / cannibalisation) | 3.454 | 3.421 | +1.0% | -0.7 to 2.6 | 0.275 |

CIs for ratios are user-level bootstrap (3,000 draws); differences use Welch standard errors. Orders per converting user is conditional on a post-treatment outcome and is descriptive only.

**What this says.** Free delivery does not recruit more night users (conversion +1.7%, not significant); it makes existing night users order more often (+14.9%). AOV is unchanged. Margin per user drops 31% (**-₹12.48 per user, CI -₹14.2 to -₹10.8**) because each free-delivery night order earns ₹37.26 vs ₹61.99 for control before store cost.

**Novelty effect.** Weekly lift: wk1 +37%, wk2 +27%, wk3 +12%, wk4 +14%, wk5 +10%, wk6 +13%, wk7 +7%, wk8 -0%. The user-week regression slope of the treatment effect is **-0.0034 orders per user per week** (CI -0.0043 to -0.0025, p < 0.001) against a control mean of 0.081, i.e. the lift decays. Windows: weeks 1-2 +32%, weeks 3-4 +13%, weeks 5-6 +11%, weeks 7-8 +3.7% (CI -2.3 to 9.6, not significant). The pooled +15% overstates the steady state; weeks 5-8 give +7.5%.

![Novelty](../outputs/charts/experiment_novelty.png)

**Can this result be wrong?** (1) Eight weeks may be too short to see the true steady state. (2) A pricing effect (₹25 to ₹0) is confounded with the "free" framing; I cannot separate them. (3) No interference check: control users share stores and riders with treated users. (4) Weekly CIs are wide (about +/-9 points), so "zero by week 8" means "not distinguishable from zero". (5) The tenure imbalance above. None of these reverses the margin conclusion: even the pooled +15% is far below the +66% needed.

# 6. Decision scenarios (8-week basis, ₹)

Built from the randomised arms scaled to all users of each city, with the full fixed store cost.

| City | Status quo | ₹25 fee for all | Free for all (steady state) | Shut nights |
|---|---|---|---|---|
| Bengaluru | -17,816 | 75,430 | -139,647 | 0 |
| Mumbai | -84,422 | -6,086 | -175,849 | 0 |
| Gurugram | -265,380 | -226,502 | -312,932 | 0 |
| Hyderabad | -263,896 | -210,871 | -330,641 | 0 |
| Total | -631,513 | -368,029 | -959,069 | 0 |

Best mix: ₹25 fee in Bengaluru and Mumbai, nights off in Gurugram and Hyderabad = ₹69,344 versus -₹631,513 today (swing ₹700,858). Caveat: closing nights in a city assumes no day-demand loss, which the data supports (no day halo).

# 7. Bonus

**Do night users order more by day?** No. Night users: 3.45 day orders per user pre-launch, 3.44 after; non-night users 3.40 to 3.44 (difference-in-differences -0.05, observational and self-selected). The randomised check agrees: free delivery changes day orders by +1.0% (CI -0.7 to 2.6).

**4-week night demand forecast** (Poisson regression, trend + day-of-week, per city): about **13,955 night orders over the next 28 days** (3,514 per week, slowly declining) versus 14,280 in the last 4 weeks. 14-day holdout WAPE: total 3.3%, Bengaluru 6.6%, Gurugram 7.0%, Hyderabad 6.8%, Mumbai 9.7% (its 80% interval covered only 64% of days, so treat Mumbai bands as too narrow). The forecast assumes the current mix of free and fee arms continues; removing free delivery would remove the novelty-driven part. File: `outputs/night_demand_forecast_4w.csv`.

![Forecast](../outputs/charts/night_forecast.png)

**Ask the data.** The dashboard's last tab turns a plain-English question into a read-only DuckDB query (Claude when an API key is configured, presets otherwise); only a single SELECT is executed.

# 8. AI judgment (M7)

**Where AI helped.** I used Claude to (a) profile the raw file and surface the planted issues quickly (the same order appearing as an IST app row and a UTC legacy_pos row), (b) write the DuckDB cleaning and answer SQL, (c) write the bootstrap and regression code for the experiment, and (d) scaffold the Streamlit dashboard and this report from the result files.

**How I checked it.** (1) *Row reconciliation:* 340,249 - 3,702 - 900 - 10,005 - 8,661 = 316,981 ties to Q1. (2) *The +5:30 shift:* instead of trusting the assumption I tested it: refund rows are stamped exactly 6h after their parent only when UTC rows are shifted by +5:30. (3) *Independent recomputation:* duplicate structure, refund linkage and test orders were first profiled in pandas and then reproduced in SQL; counts matched. (4) *Hand arithmetic:* night CM = 113.71 - 58.00 - 7.00 - 70.23 = -21.52. (5) *Dashboard vs SQL:* filtering the dashboard to Hyderabad and the night band returned 5,061 orders and -₹52.1 per order, matching Q7. (6) *Sanity bounds on every scenario total.*

**One place AI was wrong.** The first version of the scenario script scaled steady-state night orders from weeks 5-8 (4 weeks) against the store cost for 8 weeks, so "free delivery for all" looked like a ₹1.51M loss instead of the correct ₹0.96M. I caught it because the steady-state column was far below the 8-week-average column even though the weekly lift had fallen only modestly; I traced it, doubled the 4-week volume to an 8-week basis and re-ran. A smaller slip: the first parquet export stored the cost parameters as DECIMAL, which crashed pandas arithmetic until I cast them to DOUBLE. The lesson: an AI-written number needs a reconciliation or a bound before it goes in a memo.

# Appendix A. Answer table with queries (M3)

Definitions: night = 00:00-03:59 IST; since launch = on/after 28 Sep 2026 00:00 IST; cleaned delivered orders. Full SQL: `sql/02_answers.sql` (run by `src/run_pipeline.py`); schema built in `sql/01_clean.sql`.

| # | Question | Answer | Query |
|---|---|---|---|
| 1 | Delivered orders after cleaning (all 16 weeks) | **316,981** | <code>SELECT count(*) AS delivered_orders FROM order_fact;</code> |
| 2 | Net GMV (GMV - refunds) by city since launch, ranked | **1. Bengaluru ₹32,123,772; 2. Mumbai ₹29,164,027; 3. Gurugram ₹17,017,373; 4. Hyderabad ₹16,815,853** | <code>SELECT rank() OVER (ORDER BY sum(gmv) - sum(refund_amount) DESC) AS rnk, city,        round(sum(gmv), 2) AS gmv, round(sum(refund_amount), 2) AS refunds,        round(sum(gmv) - sum(refund_amount), 2) AS net_gmv FROM order_fact WHERE since_launch GROUP BY city ORDER BY net_gmv DESC;</code> |
| 3 | Share of orders since launch that are night orders (%) | **16.89% (29,343 of 173,726)** | <code>SELECT round(100.0 * count(*) FILTER (WHERE is_night) / count(*), 2) AS night_share_pct,        count(*) FILTER (WHERE is_night) AS night_orders, count(*) AS all_orders FROM order_fact WHERE since_launch;</code> |
| 4 | Average order value (GMV), night vs day, since launch | **Night ₹475.08; Day ₹575.30** | <code>SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, count(*) AS orders, round(avg(gmv), 2) AS aov FROM order_fact WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;</code> |
| 5 | On-time % (delivered_minutes <= promised_minutes), night vs day, since launch | **Night 80.31%; Day 66.58%** | <code>SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,        round(100.0 * avg(on_time::INT), 2) AS on_time_pct FROM order_fact WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;</code> |
| 6 | Contribution margin per order, night vs day, since launch | **Night -₹21.52; Day ₹97.17 per order** | <code>--     CM = 22% x (GMV - discount) + delivery fee - rider cost (by hour) - packaging 7 - night store cost (incl. empty store-nights) SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, count(*) AS orders,        round(avg(net_revenue), 2) AS net_revenue_per_order, round(avg(rider_cost), 2) AS rider_per_order,        round(avg(packaging_cost), 2) AS packaging_per_order, round(avg(store_cost), 2) AS store_cost_per_order,        round(avg(contribution_margin), 2) AS cm_per_order, round(sum(contribution_margin), 0) AS total_cm FROM order_fact_cm WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;</code> |
| 7 | City with the most negative contribution margin per NIGHT order | **Hyderabad (-₹52.14 per night order; next: Gurugram -₹50.65)** | <code>SELECT city, count(*) AS night_orders, round(avg(contribution_margin), 2) AS cm_per_night_order FROM order_fact_cm WHERE since_launch AND is_night GROUP BY city ORDER BY cm_per_night_order;</code> |
| 8 | Night repeat rate = % of customers with a night order since launch who placed >= 2 | **85.72% (7,687 of 8,968 night customers)** | <code>WITH c AS (SELECT customer_id, count(*) AS n FROM order_fact WHERE since_launch AND is_night GROUP BY 1) SELECT round(100.0 * count(*) FILTER (WHERE n >= 2) / count(*), 2) AS night_repeat_pct,        count(*) AS night_customers, count(*) FILTER (WHERE n >= 2) AS repeaters FROM c;</code> |
| 9 | Refund rate (refunded GMV / GMV), night vs day, since launch | **Night 2.72%; Day 1.81%** | <code>SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,        round(100.0 * sum(refund_amount) / sum(gmv), 2) AS refund_rate_pct,        round(sum(refund_amount), 2) AS refunded_gmv, round(sum(gmv), 2) AS gmv FROM order_fact WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;</code> |
| 10 | Duplicate order rows removed (rows beyond the first per order_id, refund rows included) | **3,702 (3,579 order rows + 123 refund rows)** | <code>SELECT (SELECT count(*) FROM stg) - (SELECT count(*) FROM dedup) AS duplicate_rows_removed,        (SELECT count(*) FROM stg WHERE NOT is_refund_row) - (SELECT count(*) FROM dedup WHERE NOT is_refund_row) AS of_which_order_rows,        (SELECT count(*) FROM stg WHERE is_refund_row) - (SELECT count(*) FROM dedup WHERE is_refund_row) AS of_which_refund_rows;</code> |
| 11 | Raw rows whose timestamp is stamped in UTC (trailing 'Z', all legacy_pos) | **102,224** | <code>SELECT count(*) AS utc_rows FROM raw WHERE created_at LIKE '%Z';</code> |
| 12 | Experiment: night orders per assigned user since launch, by group, and % lift | **Free delivery 0.7467 vs control 0.6501 night orders per assigned user; lift +14.85%** | <code>WITH users AS (SELECT experiment_group, count(*) AS users FROM experiment GROUP BY 1),      ords AS (SELECT experiment_group, count(*) AS night_orders FROM order_fact               WHERE since_launch AND is_night GROUP BY 1),      g AS (SELECT u.experiment_group, u.users, o.night_orders, o.night_orders * 1.0 / u.users AS opu            FROM users u JOIN ords o USING (experiment_group)) SELECT max(CASE WHEN experiment_group = 'free_delivery' THEN users END)       AS fd_users,        max(CASE WHEN experiment_group = 'free_delivery' THEN night_orders END) AS fd_night_orders,        round(max(CASE WHEN experiment_group = 'free_delivery' THEN opu END), 4) AS fd_orders_per_user,        max(CASE WHEN experiment_group = 'control' THEN users END)              AS ctrl_users,        max(CASE WHEN experiment_group = 'control' THEN night_orders END)       AS ctrl_night_orders,        round(max(CASE WHEN experiment_group = 'control' THEN opu END), 4)      AS ctrl_orders_per_user,        round(100 * (max(CASE WHEN experiment_group = 'free_delivery' THEN opu END)                   / max(CASE WHEN experiment_group = 'control' THEN opu END) - 1), 2) AS lift_pct FROM g;</code> |

# Appendix B. Reproduce

`pip install -r requirements.txt`, put the dataset CSVs in `data/raw/`, then `python src/run_pipeline.py && python src/experiment.py && python src/economics.py && python src/scenarios.py && python src/build_report.py`. Dashboard: `streamlit run dashboard/app.py`.
