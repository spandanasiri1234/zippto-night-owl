# Walkthrough prep (20 min). You must be able to explain every line.

## 1. A cleaning decision
**Dedup on `order_id`, keep the `app` copy.** Why: 3,702 extra rows; the same order arrives from `app` (IST) and `legacy_pos` (UTC), or twice from one system. Only 1,133 are byte-identical, so a `DROP DUPLICATES` on all columns would miss ~2,570 because city spelling and timestamp format differ. After normalising I checked every field is equal inside each duplicate group (query: group by order_id, count distinct per column = 1), so which copy we keep does not matter.
**Why dedup before removing tests/refunds:** the 3,702 in Q10 includes 123 duplicated refund rows. Say clearly that Q10 = 3,702 total (3,579 + 123).
**Refunds to parent's timestamp:** refund rows are stamped +6h. Using their own timestamp would flip 4,303 refunds between night and day.
**UTC:** IST = UTC + 5:30. Proof: refund minus parent timestamp is exactly 6h only after the shift. 15,484 clean orders change night/day bucket if you get this wrong.

## 2. How margin was computed
Per order: 0.22 x (GMV - discount) + delivery fee (net revenue) - rider cost by IST order hour (58 for 00-03) - 7 packaging - store cost. Store cost: 16 night-enabled stores x 56 nights x 2,300 = 2,060,800, divided by each city's night orders (4 stores x 56 x 2,300 = 515,200 per city). "Including store-nights with no orders" means the cost is charged for every store-night, not only those with orders (here none were empty, so it changes nothing, but the logic is built in: `night_store_cost` table). Night per order: 113.71 - 58 - 7 - 70.23 = -21.52. Refunds are not in the headline (cost-sheet definition); sensitivities: -24.4 (22% margin lost), -34.4 (full refund).
Break-even: 2,300 / (113.71-58-7 = 48.71) = 47.2 orders per store-night vs 32.7 actual.

## 3. Could the experiment result be wrong?
Yes, and say how: (a) novelty: weekly lift 37% to ~0%, so the pooled +14.9% overstates steady state; (b) 8 weeks only, weekly CIs about +/-9 pts; (c) fee change and "free" framing are confounded; (d) spill-over between arms through shared stores/riders is untested; (e) tenure imbalance p=0.009 but standardised diff 0.026 (negligible; 1 of 5 checks); (f) the city scenarios extrapolate the arms to all users. Conclusion survives: even +14.9% is far below the +66% needed to break even.
Method points: intention-to-treat per assigned user (denominator = all 21,098 / 20,902), SRM test, user-level bootstrap for ratios, cluster-robust regression for the week trend, orders-per-converter is conditional so descriptive only.

## 4. Likely follow-ups
- Why is night on-time better (80% vs 67%)? Fewer orders per rider; not a margin driver.
- What if rider night rate = day rate? CM +2.5 (about break-even).
- Why not use `delivered_minutes <= promised_minutes` strictly? Inclusive, "within the promised minutes".
- Where is the dashboard number checked? Hyderabad + Night band shows 5,061 orders and -52.1 margin, equal to Q7.
- AI judgment: the steady-state scenario bug (4 weeks of orders vs 8 weeks of store cost). Be ready to explain it and add your own.
