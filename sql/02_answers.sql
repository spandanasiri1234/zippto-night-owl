-- 02_answers.sql : the 12 business questions. Each block starts with "-- Qn:" and is run by src/run_pipeline.py.
-- Night = 00:00-03:59:59 IST. Since launch = ts_ist >= 2026-09-28 00:00 IST. Cleaned delivered orders only.

-- Q1: Delivered orders after cleaning (all 16 weeks)
SELECT count(*) AS delivered_orders FROM order_fact;

-- Q2: Net GMV (GMV - refunds) by city since launch, ranked
SELECT rank() OVER (ORDER BY sum(gmv) - sum(refund_amount) DESC) AS rnk, city,
       round(sum(gmv), 2) AS gmv, round(sum(refund_amount), 2) AS refunds,
       round(sum(gmv) - sum(refund_amount), 2) AS net_gmv
FROM order_fact WHERE since_launch GROUP BY city ORDER BY net_gmv DESC;

-- Q3: Share of orders since launch that are night orders (%)
SELECT round(100.0 * count(*) FILTER (WHERE is_night) / count(*), 2) AS night_share_pct,
       count(*) FILTER (WHERE is_night) AS night_orders, count(*) AS all_orders
FROM order_fact WHERE since_launch;

-- Q4: Average order value (GMV), night vs day, since launch
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, count(*) AS orders, round(avg(gmv), 2) AS aov
FROM order_fact WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

-- Q5: On-time % (delivered_minutes <= promised_minutes), night vs day, since launch
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(100.0 * avg(on_time::INT), 2) AS on_time_pct
FROM order_fact WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

-- Q6: Contribution margin per order, night vs day, since launch
--     CM = 22% x (GMV - discount) + delivery fee - rider cost (by hour) - packaging 7 - night store cost (incl. empty store-nights)
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, count(*) AS orders,
       round(avg(net_revenue), 2) AS net_revenue_per_order, round(avg(rider_cost), 2) AS rider_per_order,
       round(avg(packaging_cost), 2) AS packaging_per_order, round(avg(store_cost), 2) AS store_cost_per_order,
       round(avg(contribution_margin), 2) AS cm_per_order, round(sum(contribution_margin), 0) AS total_cm
FROM order_fact_cm WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

-- Q7: City with the most negative contribution margin per NIGHT order
SELECT city, count(*) AS night_orders, round(avg(contribution_margin), 2) AS cm_per_night_order
FROM order_fact_cm WHERE since_launch AND is_night GROUP BY city ORDER BY cm_per_night_order;

-- Q8: Night repeat rate = % of customers with a night order since launch who placed >= 2
WITH c AS (SELECT customer_id, count(*) AS n FROM order_fact WHERE since_launch AND is_night GROUP BY 1)
SELECT round(100.0 * count(*) FILTER (WHERE n >= 2) / count(*), 2) AS night_repeat_pct,
       count(*) AS night_customers, count(*) FILTER (WHERE n >= 2) AS repeaters FROM c;

-- Q9: Refund rate (refunded GMV / GMV), night vs day, since launch
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(100.0 * sum(refund_amount) / sum(gmv), 2) AS refund_rate_pct,
       round(sum(refund_amount), 2) AS refunded_gmv, round(sum(gmv), 2) AS gmv
FROM order_fact WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

-- Q10: Duplicate order rows removed (rows beyond the first per order_id, refund rows included)
SELECT (SELECT count(*) FROM stg) - (SELECT count(*) FROM dedup) AS duplicate_rows_removed,
       (SELECT count(*) FROM stg WHERE NOT is_refund_row) - (SELECT count(*) FROM dedup WHERE NOT is_refund_row) AS of_which_order_rows,
       (SELECT count(*) FROM stg WHERE is_refund_row) - (SELECT count(*) FROM dedup WHERE is_refund_row) AS of_which_refund_rows;

-- Q11: Raw rows whose timestamp is stamped in UTC (trailing 'Z', all legacy_pos)
SELECT count(*) AS utc_rows FROM raw WHERE created_at LIKE '%Z';

-- Q12: Experiment: night orders per assigned user since launch, by group, and % lift
WITH users AS (SELECT experiment_group, count(*) AS users FROM experiment GROUP BY 1),
     ords AS (SELECT experiment_group, count(*) AS night_orders FROM order_fact
              WHERE since_launch AND is_night GROUP BY 1),
     g AS (SELECT u.experiment_group, u.users, o.night_orders, o.night_orders * 1.0 / u.users AS opu
           FROM users u JOIN ords o USING (experiment_group))
SELECT max(CASE WHEN experiment_group = 'free_delivery' THEN users END)       AS fd_users,
       max(CASE WHEN experiment_group = 'free_delivery' THEN night_orders END) AS fd_night_orders,
       round(max(CASE WHEN experiment_group = 'free_delivery' THEN opu END), 4) AS fd_orders_per_user,
       max(CASE WHEN experiment_group = 'control' THEN users END)              AS ctrl_users,
       max(CASE WHEN experiment_group = 'control' THEN night_orders END)       AS ctrl_night_orders,
       round(max(CASE WHEN experiment_group = 'control' THEN opu END), 4)      AS ctrl_orders_per_user,
       round(100 * (max(CASE WHEN experiment_group = 'free_delivery' THEN opu END)
                  / max(CASE WHEN experiment_group = 'control' THEN opu END) - 1), 2) AS lift_pct
FROM g;
