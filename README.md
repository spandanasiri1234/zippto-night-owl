# Zippto Night Owl: are late-night orders making or losing money?

Round 2 solution (Data Analyst, Gen AI). **Answer in one line:** night orders lose ₹21.52 each (day +₹97.17); free night delivery's lift is a novelty that fades to ~0 by week 8 and cuts margin per user 31%. Recommendation: end free delivery, keep nights in Bengaluru (Mumbai on probation), pause Gurugram and Hyderabad.

| Deliverable | Where |
|---|---|
| Report (PDF) | `report/report.pdf` (source `report/REPORT.md`) |
| CFO memo, 1 page (M6) | `report/cfo_memo.pdf` |
| Data quality log (M1) | report section 2, `outputs/data_quality_log.csv`, `sql/01_clean.sql` |
| Unit economics (M2) | report section 3, `outputs/cm_by_hour_band_city.csv` |
| 12 answers + queries (M3) | `report/ANSWER_TABLE.md`, `sql/02_answers.sql`, `outputs/answers.json` |
| Experiment readout (M4) | report section 5, `src/experiment.py`, `outputs/experiment_results.json` |
| Dashboard (M5) | `dashboard/app.py` (Streamlit), live link: https://your-app-name.streamlit.app |
| AI judgment (M7) | report section 8 |
| Bonus | forecast `outputs/night_demand_forecast_4w.csv`; day-demand check (report s.7); "Ask the data" tab in the dashboard |

## Reproduce
```bash
pip install -r requirements.txt
# put orders.csv, customers.csv, stores.csv, riders.csv, experiment_assignment.csv, cost_rider_by_hour.csv, cost_sheet.json in data/raw/
python src/run_pipeline.py   # SQL cleaning (DuckDB), 12 answers, data-quality log, parquet exports
python src/experiment.py     # randomisation checks, effects, CIs, novelty
python src/economics.py      # margin build-up, break-even, sensitivities, bonus analyses
python src/scenarios.py      # decision scenarios by city
python src/build_report.py   # report, memo, PDFs (needs pandoc + wkhtmltopdf)
streamlit run dashboard/app.py
```

## Key definitions
Night = 00:00-03:59 IST. Since launch = on/after 28 Sep 2026 00:00 IST. UTC rows (trailing `Z`) shifted +5:30. Margin = 22% x (GMV - discount) + delivery fee - rider (by hour) - ₹7 packaging - night store cost (₹2,300 x 16 stores x 56 nights, spread over each city's night orders). Refunds are attributed to the parent order.

## Deploy the dashboard (Streamlit Community Cloud)
Push this repo (keep `data/processed/` and `outputs/`), create an app pointing to `dashboard/app.py`. Optional "Ask the data" with Claude: add `ANTHROPIC_API_KEY` in app secrets.
