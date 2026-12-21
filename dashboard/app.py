"""Zippto Night Owl dashboard (Streamlit).  Run:  streamlit run dashboard/app.py
Reads data/processed/*.parquet produced by src/run_pipeline.py (committed to the repo so Streamlit Cloud can deploy as-is)."""
import json, os, re
from pathlib import Path
import duckdb, numpy as np, pandas as pd, plotly.express as px, plotly.graph_objects as go, streamlit as st

ROOT = Path(__file__).resolve().parents[1]
st.set_page_config(page_title="Zippto Night Owl", page_icon="🦉", layout="wide")
BANDS = ["Night 00-04", "Early 04-08", "Morning 08-12", "Afternoon 12-17", "Evening 17-22", "Late 22-24"]

@st.cache_data
def load():
    f = pd.read_parquet(ROOT / "data/processed/order_fact.parquet")
    f["order_date"] = pd.to_datetime(f.order_date); f["week_start"] = pd.to_datetime(f.week_start)
    f["period"] = np.where(f.is_night, "Night", "Day")
    return f
F = load()
STORE_COST = pd.read_csv(ROOT / "data/processed/night_store_cost.csv")

# ---------------- sidebar filters ----------------
st.sidebar.title("🦉 Filters")
scope = st.sidebar.radio("Time scope", ["Since launch (28 Sep)", "All 16 weeks"], index=0)
cities = st.sidebar.multiselect("City", sorted(F.city.unique()), default=sorted(F.city.unique()))
bands = st.sidebar.multiselect("Hour band", BANDS, default=BANDS)
weeks = sorted(F.week_start.dt.date.unique())
wk_rng = st.sidebar.select_slider("Week (Monday start)", options=weeks, value=(weeks[0], weeks[-1]))
groups = st.sidebar.multiselect("Experiment group", ["free_delivery", "control"], default=["free_delivery", "control"])
st.sidebar.caption("Store cost (₹2,300 per night-enabled store per night, incl. empty store-nights) is spread over each city's night orders since launch, so margin/order stays correct under any filter.")

d = F[F.city.isin(cities) & F.hour_band.isin(bands) & F.experiment_group.isin(groups)
      & (F.week_start.dt.date >= wk_rng[0]) & (F.week_start.dt.date <= wk_rng[1])]
if scope.startswith("Since"): d = d[d.since_launch]

def kpis(x):
    n = len(x)
    if n == 0: return dict(orders=0, gmv=0, aov=0, cm=0, repeat=0, ontime=0)
    cust = x.groupby("customer_id").size()
    return dict(orders=n, gmv=x.gmv.sum(), aov=x.gmv.mean(), cm=x.contribution_margin.mean(),
                repeat=100 * (cust >= 2).mean(), ontime=100 * x.on_time.mean())

st.title("Zippto Night Owl: are late-night orders making or losing money?")
tab1, tab2, tab3, tab4, tab5 = st.tabs(["Overview", "Unit economics", "Experiment", "Data quality", "Ask the data"])

with tab1:
    k = kpis(d); c = st.columns(6)
    c[0].metric("Orders", f"{k['orders']:,}"); c[1].metric("GMV", f"₹{k['gmv']/1e6:,.2f}M"); c[2].metric("AOV", f"₹{k['aov']:,.0f}")
    c[3].metric("Margin / order", f"₹{k['cm']:,.1f}"); c[4].metric("Repeat rate (≥2 orders)", f"{k['repeat']:.1f}%"); c[5].metric("On-time", f"{k['ontime']:.1f}%")
    st.caption("Repeat rate = % of customers in the filtered set with 2+ orders. Net GMV (after refunds) = GMV − refunds, shown in the table below.")
    cmp = d.groupby("period").apply(lambda x: pd.Series(kpis(x))).reindex(["Night", "Day"]).dropna(how="all")
    st.subheader("Night vs day"); st.dataframe(cmp.rename(columns={"orders": "Orders", "gmv": "GMV", "aov": "AOV", "cm": "Margin/order", "repeat": "Repeat %", "ontime": "On-time %"}).round(2), width="stretch")
    L, R = st.columns(2)
    wk = d.groupby(["week_start", "period"]).agg(orders=("order_id", "count"), cm=("contribution_margin", "mean")).reset_index()
    L.plotly_chart(px.line(wk, x="week_start", y="orders", color="period", markers=True, title="Orders per week"), width="stretch")
    R.plotly_chart(px.line(wk, x="week_start", y="cm", color="period", markers=True, title="Margin per order by week (₹)"), width="stretch")
    st.subheader("Drill-down")
    lvl = st.radio("Drill by", ["City", "Store", "Hour of day", "Customer-level sample"], horizontal=True)
    if lvl == "City": g = d.groupby("city")
    elif lvl == "Store": g = d.groupby(["city", "store_id"])
    elif lvl == "Hour of day": g = d.groupby("hr")
    if lvl != "Customer-level sample":
        t = g.agg(orders=("order_id", "count"), gmv=("gmv", "sum"), refunds=("refund_amount", "sum"), aov=("gmv", "mean"), margin_per_order=("contribution_margin", "mean"),
                  total_margin=("contribution_margin", "sum"), on_time_pct=("on_time", lambda s: 100 * s.mean())).round(2).reset_index()
        t["net_gmv"] = (t.gmv - t.refunds).round(0)
        st.dataframe(t, width="stretch")
        if lvl == "Hour of day": st.plotly_chart(px.bar(t, x="hr", y="margin_per_order", title="Margin per order by hour (₹)"), width="stretch")
    else:
        st.dataframe(d.sort_values("ts_ist").head(500)[["order_id", "customer_id", "store_id", "city", "ts_ist", "hour_band", "gmv", "discount", "delivery_fee", "refund_amount", "on_time", "contribution_margin", "experiment_group"]], width="stretch")

with tab2:
    st.subheader("Contribution margin build-up per order")
    s = F[F.since_launch]
    parts = pd.DataFrame({p: [(0.22 * (x.gmv - x.discount)).mean(), x.delivery_fee.mean(), -x.rider_cost.mean(), -x.packaging_cost.mean(), -x.store_cost.mean(), x.contribution_margin.mean()]
                          for p, x in [("Night", s[s.is_night]), ("Day", s[~s.is_night])]},
                         index=["22% goods margin", "Delivery fee", "Rider", "Packaging", "Night store cost", "Contribution margin"]).round(2)
    a, b = st.columns([1, 2]); a.dataframe(parts, width="stretch")
    b.plotly_chart(px.bar(parts.reset_index().melt("index"), x="index", y="value", color="variable", barmode="group", labels={"index": "", "value": "₹ per order"}), width="stretch")
    st.subheader("Margin per order by hour band × city (since launch)")
    hb = s.groupby(["hour_band", "city"]).contribution_margin.mean().unstack().reindex(BANDS).round(1)
    st.dataframe(hb.style.background_gradient(cmap="RdYlGn", axis=None), width="stretch")
    st.subheader("Break-even: night orders per store-night")
    n = s[s.is_night]; rows = []
    for c_, x in n.groupby("city"):
        v = (x.net_revenue - x.rider_cost - x.packaging_cost).mean(); rows.append(dict(city=c_, actual=len(x) / (4 * x.order_date.nunique()), break_even=2300 / v, margin_per_order=x.contribution_margin.mean()))
    be = pd.DataFrame(rows).round(1); st.dataframe(be, width="stretch")
    st.plotly_chart(px.bar(be.melt("city", ["actual", "break_even"]), x="city", y="value", color="variable", barmode="group"), width="stretch")

with tab3:
    ex = json.loads((ROOT / "outputs/experiment_results.json").read_text())
    st.subheader("Free night delivery vs control (since launch, all 42,000 assigned users)")
    e = pd.DataFrame(ex["effects"])[["metric", "free", "control", "lift_pct", "lift_ci_pct", "p"]]
    e["lift_ci_pct"] = e.lift_ci_pct.apply(lambda v: "n/a" if v is None or (isinstance(v, list) and any(x is None for x in v)) else f"[{v[0]:.1f}, {v[1]:.1f}]")
    st.dataframe(e.round(4), width="stretch")
    w = pd.DataFrame(ex["weekly"])
    fig = go.Figure(); fig.add_scatter(x=w.wk, y=w.lift_pct, mode="lines+markers", name="Lift %", error_y=dict(type="data", symmetric=False, array=w.lift_hi - w.lift_pct, arrayminus=w.lift_pct - w.lift_lo))
    fig.add_hline(y=0, line_dash="dash"); fig.update_layout(title="Novelty effect: weekly lift of night orders per user (95% CI)", xaxis_title="Week since launch", yaxis_title="% lift")
    st.plotly_chart(fig, width="stretch")
    st.dataframe(pd.DataFrame(ex["windows"]).round(3), width="stretch")
    st.write("Randomisation checks"); st.json(ex["randomisation"], expanded=False)
    sc = pd.read_csv(ROOT / "outputs/decision_scenarios.csv"); st.subheader("Decision scenarios: 8-week night contribution (₹)"); st.dataframe(sc.round(0), width="stretch")

with tab4:
    st.dataframe(pd.read_csv(ROOT / "outputs/data_quality_log.csv"), width="stretch", height=700)

with tab5:
    st.subheader("Ask the data")
    st.caption("Type a question in plain English. With an ANTHROPIC_API_KEY (Streamlit secret or env var) Claude writes a read-only DuckDB query over `order_fact`; without one, pick a preset.")
    con = duckdb.connect(); con.register("order_fact", F.drop(columns=["period"]).assign(order_date=F.order_date.dt.date, week_start=F.week_start.dt.date))
    schema = "order_fact(" + ", ".join(f"{c} {t}" for c, t in zip(F.drop(columns=['period']).columns, F.drop(columns=['period']).dtypes.astype(str))) + ")"
    presets = {
        "Night vs day margin per order since launch": "SELECT is_night, count(*) orders, round(avg(contribution_margin),2) cm_per_order FROM order_fact WHERE since_launch GROUP BY 1",
        "Weekly night orders": "SELECT week_start, count(*) night_orders FROM order_fact WHERE is_night AND since_launch GROUP BY 1 ORDER BY 1",
        "Top 10 stores by night margin": "SELECT store_id, city, count(*) orders, round(sum(contribution_margin)) total_cm FROM order_fact WHERE is_night AND since_launch GROUP BY 1,2 ORDER BY total_cm DESC LIMIT 10",
        "Refund rate by city (night)": "SELECT city, round(100*sum(refund_amount)/sum(gmv),2) refund_pct FROM order_fact WHERE is_night AND since_launch GROUP BY 1 ORDER BY 2 DESC"}
    q = st.text_input("Your question", placeholder="Which store had the worst night margin in Hyderabad?")
    preset = st.selectbox("…or a preset", ["(none)"] + list(presets))
    sql = None
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        try: key = st.secrets["ANTHROPIC_API_KEY"]
        except Exception: key = None
    if q and key:
        try:
            import anthropic
            msg = anthropic.Anthropic(api_key=key).messages.create(model="claude-sonnet-4-6", max_tokens=600, system=(
                "You write ONE read-only DuckDB SQL SELECT query for the table " + schema + ". Night = is_night. 'Since launch' = since_launch. "
                "contribution_margin is per order in INR (night store cost already allocated). refund_amount is per order. Return only SQL, no markdown."),
                messages=[{"role": "user", "content": q}])
            sql = re.sub(r"^```(?:sql)?|```$", "", msg.content[0].text.strip()).strip()
        except Exception as ex_:
            st.error(f"LLM call failed: {ex_}")
    elif q: st.info("No API key set: choose a preset instead.")
    if preset != "(none)": sql = presets[preset]
    if sql:
        st.code(sql, language="sql")
        if re.match(r"(?is)^\s*(with|select)\b", sql) and not re.search(r"(?i)\b(insert|update|delete|drop|create|alter|copy|attach|pragma|install|load)\b|;\s*\S", sql):
            try: st.dataframe(con.execute(sql).df(), width="stretch")
            except Exception as ex_: st.error(str(ex_))
        else: st.error("Only a single read-only SELECT is allowed.")
