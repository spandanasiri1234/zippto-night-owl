-- 01_clean.sql : raw -> clean tables (DuckDB). Run from repo root.
-- Every step logs rows before/after in dq_log (see src/run_pipeline.py).

CREATE OR REPLACE TABLE raw AS
SELECT * FROM read_csv('data/raw/orders.csv', header = true,
       types = {'created_at': 'VARCHAR', 'order_id': 'VARCHAR', 'customer_id': 'VARCHAR', 'promo_code': 'VARCHAR'});

-- Step 1: normalise timestamps to IST, canonical city, flag refund rows.
-- legacy_pos rows carry a trailing 'Z' = UTC; app rows are already IST. IST = UTC + 5:30.
CREATE OR REPLACE TABLE stg AS
SELECT *,
  created_at LIKE '%Z'                                            AS ts_is_utc,
  CASE WHEN created_at LIKE '%Z'
       THEN strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL 330 MINUTE
       ELSE strptime(created_at, '%Y-%m-%d %H:%M:%S') END         AS ts_ist,
  CASE lower(trim(city))
       WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
       WHEN 'mumbai' THEN 'Mumbai'       WHEN 'bombay' THEN 'Mumbai'
       WHEN 'gurugram' THEN 'Gurugram'   WHEN 'gurgaon' THEN 'Gurugram'
       WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd' THEN 'Hyderabad' END AS city_clean,
  order_id LIKE '%-R'                                             AS is_refund_row
FROM raw;

-- Step 2: de-duplicate on order_id. The same order was written by both systems / twice;
-- after IST normalisation the copies are identical in every field, so keep one (prefer 'app').
CREATE OR REPLACE TABLE dedup AS
SELECT * EXCLUDE (rn) FROM (
  SELECT *, row_number() OVER (PARTITION BY order_id ORDER BY (source_system = 'app') DESC, ts_ist) AS rn
  FROM stg) WHERE rn = 1;

-- Step 3: remove test orders (is_test flag; customer C_TEST_QA, order ids 'T…', gmv = 1.00).
CREATE OR REPLACE TABLE no_test AS SELECT * FROM dedup WHERE NOT is_test;

-- Step 4: refunds are separate negative rows (order_id = '<parent>-R'). Keep them in their own table,
-- link to the parent and attribute them to the PARENT's timestamp/city (the refund row is stamped +6h
-- after the order, which can flip night/day if we used its own timestamp).
CREATE OR REPLACE TABLE refunds AS
SELECT substr(order_id, 1, length(order_id) - 2) AS order_id, -gmv AS refund_amount
FROM no_test WHERE is_refund_row;

-- Step 5: cleaned delivered orders (drops CANCELLED and the refund rows).
CREATE OR REPLACE TABLE clean_orders AS
SELECT * FROM no_test WHERE NOT is_refund_row AND status = 'DELIVERED';

-- Dimensions
CREATE OR REPLACE TABLE stores AS SELECT * FROM read_csv('data/raw/stores.csv', header = true);
CREATE OR REPLACE TABLE customers AS SELECT * FROM read_csv('data/raw/customers.csv', header = true);
CREATE OR REPLACE TABLE experiment AS SELECT * FROM read_csv('data/raw/experiment_assignment.csv', header = true);
CREATE OR REPLACE TABLE rider_cost AS SELECT * FROM read_csv('data/raw/cost_rider_by_hour.csv', header = true);

-- Parameters (from cost_sheet.json / questions.md)
CREATE OR REPLACE TABLE params AS SELECT
  TIMESTAMP '2026-09-28 00:00:00' AS launch_ts,
  CAST(0.22 AS DOUBLE)   AS gross_margin,
  CAST(7.0 AS DOUBLE)    AS packaging_cost,
  CAST(2300.0 AS DOUBLE) AS night_store_cost;

-- Fact table: one row per cleaned delivered order, with all derived fields.
CREATE OR REPLACE TABLE order_fact AS
SELECT
  o.order_id, o.customer_id, o.store_id, o.city_clean AS city,
  o.ts_ist, CAST(o.ts_ist AS DATE) AS order_date, hour(o.ts_ist) AS hr,
  hour(o.ts_ist) < 4 AS is_night,
  CASE WHEN hour(o.ts_ist) < 4 THEN 'Night 00-04'
       WHEN hour(o.ts_ist) < 8 THEN 'Early 04-08'
       WHEN hour(o.ts_ist) < 12 THEN 'Morning 08-12'
       WHEN hour(o.ts_ist) < 17 THEN 'Afternoon 12-17'
       WHEN hour(o.ts_ist) < 22 THEN 'Evening 17-22' ELSE 'Late 22-24' END AS hour_band,
  CAST(date_trunc('week', o.ts_ist) AS DATE) AS week_start,
  o.ts_ist >= p.launch_ts AS since_launch,
  o.gmv, o.discount, o.delivery_fee, o.promo_code, o.promised_minutes, o.delivered_minutes,
  o.delivered_minutes <= o.promised_minutes AS on_time,
  coalesce(r.refund_amount, 0) AS refund_amount,
  p.gross_margin * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
  rc.rider_cost_per_order AS rider_cost,
  p.packaging_cost AS packaging_cost,
  coalesce(e.experiment_group, 'unassigned') AS experiment_group,
  s.night_enabled
FROM clean_orders o
CROSS JOIN params p
LEFT JOIN refunds r ON r.order_id = o.order_id
LEFT JOIN rider_cost rc ON rc.hour = hour(o.ts_ist)
LEFT JOIN experiment e ON e.customer_id = o.customer_id
LEFT JOIN stores s ON s.store_id = o.store_id;

-- Night store cost: night-enabled stores x every night since launch x 2300 INR,
-- INCLUDING store-nights with zero orders, spread evenly over the city's night orders.
CREATE OR REPLACE TABLE night_store_cost AS
WITH nights AS (
  SELECT unnest(generate_series(CAST((SELECT launch_ts FROM params) AS DATE),
                                (SELECT max(order_date) FROM order_fact), INTERVAL 1 DAY))::DATE AS night_date),
store_nights AS (
  SELECT s.city, s.store_id, n.night_date FROM stores s CROSS JOIN nights n WHERE s.night_enabled)
SELECT sn.city,
       count(*)                                  AS store_nights,
       count(*) FILTER (WHERE f.n_orders IS NULL) AS empty_store_nights,
       count(*) * (SELECT night_store_cost FROM params) AS total_store_cost
FROM store_nights sn
LEFT JOIN (SELECT store_id, order_date, count(*) AS n_orders FROM order_fact
           WHERE is_night AND since_launch GROUP BY 1, 2) f
  ON f.store_id = sn.store_id AND f.order_date = sn.night_date
GROUP BY sn.city;

-- Per-order store cost (night only, since launch)
CREATE OR REPLACE TABLE order_fact_cm AS
SELECT f.*,
  CASE WHEN f.is_night AND f.since_launch
       THEN c.total_store_cost / n.night_orders ELSE 0 END AS store_cost,
  f.net_revenue - f.rider_cost - f.packaging_cost
    - CASE WHEN f.is_night AND f.since_launch THEN c.total_store_cost / n.night_orders ELSE 0 END AS contribution_margin
FROM order_fact f
LEFT JOIN night_store_cost c ON c.city = f.city
LEFT JOIN (SELECT city, count(*) AS night_orders FROM order_fact WHERE is_night AND since_launch GROUP BY 1) n
  ON n.city = f.city;
