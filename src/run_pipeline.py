"""Run the full pipeline: clean -> answers -> exports.  Usage: python src/run_pipeline.py  (from repo root)"""
import re, json, duckdb, pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
con = duckdb.connect()
import os; os.chdir(ROOT)

con.execute(Path("sql/01_clean.sql").read_text())

# ---------- answers ----------
sql = Path("sql/02_answers.sql").read_text()
blocks = re.split(r"(?m)^-- (Q\d+): ", sql)[1:]
answers = {}
for qid, body in zip(blocks[0::2], blocks[1::2]):
    title, _, query = body.partition("\n")
    query = "\n".join(l for l in query.splitlines() if l.strip()).strip()
    df = con.execute(query).df()
    answers[qid] = dict(question=title.strip(), query=query, result=df)
    print(f"\n=== {qid}: {title.strip()}\n{df.to_string(index=False)}")

out = Path("outputs"); out.mkdir(exist_ok=True)
with open(out / "answers.json", "w") as f:
    json.dump({k: dict(question=v["question"], query=v["query"], result=v["result"].to_dict("records"))
               for k, v in answers.items()}, f, indent=1, default=str)

# ---------- data-quality log ----------
dq = con.execute("""
SELECT 'Raw rows loaded' step, (SELECT count(*) FROM raw) n
UNION ALL SELECT 'Rows stamped in UTC (legacy_pos, trailing Z)', count(*) FROM raw WHERE created_at LIKE '%Z'
UNION ALL SELECT 'Raw rows with non-canonical city spelling', count(*) FROM stg WHERE trim(city) <> city_clean
UNION ALL SELECT 'Distinct raw city spellings', count(DISTINCT city) FROM raw
UNION ALL SELECT 'Refund rows (negative gmv, order_id ends -R) before dedup', count(*) FROM raw WHERE order_id LIKE '%-R'
UNION ALL SELECT 'Duplicate rows removed (total)', (SELECT count(*) FROM stg)-(SELECT count(*) FROM dedup)
UNION ALL SELECT '  of which order rows', (SELECT count(*) FROM stg WHERE NOT is_refund_row)-(SELECT count(*) FROM dedup WHERE NOT is_refund_row)
UNION ALL SELECT '  of which refund rows', (SELECT count(*) FROM stg WHERE is_refund_row)-(SELECT count(*) FROM dedup WHERE is_refund_row)
UNION ALL SELECT 'Rows after dedup', count(*) FROM dedup
UNION ALL SELECT 'Test orders removed (after dedup)', count(*) FROM dedup WHERE is_test
UNION ALL SELECT 'Test orders in raw (incl. duplicates)', count(*) FROM raw WHERE is_test
UNION ALL SELECT 'Refund rows kept (separate table, linked to parent)', count(*) FROM refunds
UNION ALL SELECT 'Cancelled orders removed', count(*) FROM no_test WHERE NOT is_refund_row AND status='CANCELLED'
UNION ALL SELECT 'Clean delivered orders', count(*) FROM clean_orders
UNION ALL SELECT 'Orders with a refund', count(*) FROM order_fact WHERE refund_amount > 0
UNION ALL SELECT 'Refund rows whose parent order is missing', count(*) FROM refunds r WHERE r.order_id NOT IN (SELECT order_id FROM clean_orders)
UNION ALL SELECT 'Refund timestamps that would flip night/day if not attributed to parent', count(*)
  FROM no_test t JOIN dedup p ON p.order_id = substr(t.order_id,1,length(t.order_id)-2)
  WHERE t.is_refund_row AND (hour(t.ts_ist) < 4) <> (hour(p.ts_ist) < 4)
UNION ALL SELECT 'Night orders mis-bucketed if UTC rows were read as IST (clean rows)', count(*)
  FROM clean_orders WHERE (hour(ts_ist) < 4) <> (hour(CASE WHEN ts_is_utc THEN ts_ist - INTERVAL 330 MINUTE ELSE ts_ist END) < 4)
UNION ALL SELECT 'Delivered orders with missing delivered_minutes', count(*) FROM clean_orders WHERE delivered_minutes IS NULL
UNION ALL SELECT 'Orders whose store city != order city (after fix)', count(*) FROM clean_orders c JOIN stores s USING(store_id) WHERE s.city <> c.city_clean
""").df()
dq.to_csv(out / "data_quality_log.csv", index=False)
print("\n", dq.to_string(index=False))

# ---------- exports for dashboard / notebooks ----------
Path("data/processed").mkdir(parents=True, exist_ok=True)
con.execute("COPY (SELECT * FROM order_fact_cm) TO 'data/processed/order_fact.parquet' (FORMAT PARQUET, COMPRESSION ZSTD)")
con.execute("COPY (SELECT * FROM night_store_cost) TO 'data/processed/night_store_cost.csv' (HEADER)")
con.execute("COPY (SELECT e.*, c.city, c.signup_date FROM experiment e JOIN customers c USING(customer_id)) TO 'data/processed/experiment_users.parquet' (FORMAT PARQUET)")
con.execute("COPY (SELECT * FROM refunds) TO 'data/processed/refunds.csv' (HEADER)")
con.close()
