"""M2 unit economics + sensitivities + bonus analyses (forecast, day-demand of night users). Run after run_pipeline.py."""
import json, numpy as np, pandas as pd
import statsmodels.api as sm
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

f = pd.read_parquet("data/processed/order_fact.parquet")
post = f[f.since_launch].copy()
res = {}
BAND_ORDER = ["Night 00-04", "Early 04-08", "Morning 08-12", "Afternoon 12-17", "Evening 17-22", "Late 22-24"]

# ---- waterfall per order: night vs day ----
def wf(d):
    return dict(orders=len(d), gmv=d.gmv.mean(), discount=-d.discount.mean(), goods_margin=0.22 * (d.gmv - d.discount).mean(),
                delivery_fee=d.delivery_fee.mean(), net_revenue=d.net_revenue.mean(), rider=-d.rider_cost.mean(),
                packaging=-d.packaging_cost.mean(), store=-d.store_cost.mean(), cm=d.contribution_margin.mean())
res["waterfall"] = {"night": wf(post[post.is_night]), "day": wf(post[~post.is_night])}

# ---- CM by hour band x city ----
t = post.groupby(["hour_band", "city"]).agg(orders=("order_id", "count"), cm_per_order=("contribution_margin", "mean"),
                                           net_rev=("net_revenue", "mean"), rider=("rider_cost", "mean"), store=("store_cost", "mean"),
                                           aov=("gmv", "mean")).reset_index()
t["hour_band"] = pd.Categorical(t.hour_band, BAND_ORDER, ordered=True); t = t.sort_values(["hour_band", "city"])
t.round(2).to_csv("outputs/cm_by_hour_band_city.csv", index=False)
res["cm_by_band"] = post.groupby("hour_band").contribution_margin.mean().reindex(BAND_ORDER).round(2).to_dict()
res["cm_by_hour"] = post.groupby("hr").contribution_margin.mean().round(2).to_dict()

# ---- break-even: orders per store-night needed ----
nt = post[post.is_night]
sn = nt.groupby(["store_id", "order_date"]).size()
n_store_nights = 16 * nt.order_date.nunique()
var_cm = (nt.net_revenue - nt.rider_cost - nt.packaging_cost).mean()
be = []
for c, d in nt.groupby("city"):
    v = (d.net_revenue - d.rider_cost - d.packaging_cost).mean(); nn = 4 * d.order_date.nunique()
    be.append(dict(city=c, orders_per_store_night=len(d) / nn, variable_margin_per_order=v, store_cost_per_night=2300,
                   breakeven_orders_per_store_night=2300 / v, gap_pct=100 * (2300 / v / (len(d) / nn) - 1)))
res["breakeven_by_city"] = be
res["breakeven_total"] = dict(orders_per_store_night=len(nt) / n_store_nights, variable_margin=var_cm, breakeven=2300 / var_cm,
                              nights=int(nt.order_date.nunique()), night_enabled_stores=16, total_store_cost=16 * nt.order_date.nunique() * 2300)

# ---- sensitivities of the headline night CM ----
def cm_night(refund_mode=None, rider_override=None, store_scale=1.0):
    d = nt.copy(); rev = d.net_revenue.copy()
    if refund_mode == "margin": rev = rev - 0.22 * d.refund_amount
    if refund_mode == "full": rev = rev - d.refund_amount
    rider = d.rider_cost if rider_override is None else rider_override
    return (rev - rider - d.packaging_cost - store_scale * d.store_cost).mean()
res["sensitivity_night_cm"] = {
    "Headline (cost sheet definition)": cm_night(),
    "Refunds cost the 22% goods margin": cm_night("margin"),
    "Refunds returned in full (worst case)": cm_night("full"),
    "Store cost excluded (variable only)": cm_night(store_scale=0),
    "Store cost halved": cm_night(store_scale=.5),
    "Night rider cost = day rate (34)": cm_night(rider_override=34.0),
    "Free-delivery arm excluded (control only, fee 25)": (nt[nt.experiment_group != "free_delivery"].pipe(lambda d: (d.net_revenue - d.rider_cost - d.packaging_cost - d.store_cost).mean())),
}
res["sensitivity_day_cm_refund_full"] = (post[~post.is_night].net_revenue - post[~post.is_night].refund_amount - post[~post.is_night].rider_cost - 7).mean()

# ---- bonus A: do night users order more during the day too? ----
cust = pd.DataFrame(index=f.customer_id.unique())
wks_pre, wks_post = 8, 8
day_pre = f[~f.since_launch & ~f.is_night].groupby("customer_id").size()
day_post = f[f.since_launch & ~f.is_night].groupby("customer_id").size()
nights = nt.groupby("customer_id").size()
u = pd.read_parquet("data/processed/experiment_users.parquet")[["customer_id", "experiment_group"]].set_index("customer_id")
u["day_pre"] = day_pre.reindex(u.index).fillna(0); u["day_post"] = day_post.reindex(u.index).fillna(0); u["n_night"] = nights.reindex(u.index).fillna(0)
u["night_user"] = u.n_night > 0
g = u.groupby("night_user")[["day_pre", "day_post"]].mean(); g["change_pct"] = 100 * (g.day_post / g.day_pre - 1)
res["bonus_day_demand"] = dict(table=g.round(3).reset_index().to_dict("records"),
    did=float((g.loc[True, "day_post"] - g.loc[True, "day_pre"]) - (g.loc[False, "day_post"] - g.loc[False, "day_pre"])),
    note="Observational: night users self-select (heavier users). Compare with randomised check: free-delivery vs control DAY orders per user, +0.95% (CI -0.7%..+2.6%).")
# dose-response within night users
u["bucket"] = pd.cut(u.n_night, [-1, 0, 1, 3, 100], labels=["0 night", "1", "2-3", "4+"])
res["bonus_dose"] = u.groupby("bucket", observed=True)[["day_pre", "day_post"]].mean().round(3).reset_index().to_dict("records")

# ---- bonus B: 4-week night-demand forecast (Poisson GLM: trend + day-of-week), by city ----
daily = nt.groupby(["order_date", "city"]).size().unstack().fillna(0)
daily.index = pd.to_datetime(daily.index)
H = 14
def design(idx, t0):
    X = pd.get_dummies(idx.dayofweek, prefix="d", drop_first=True).astype(float); X.index = idx
    X["t"] = (idx - t0).days / 7.0; X["logt"] = np.log1p((idx - t0).days)  # allow decaying growth
    return sm.add_constant(X, has_constant="add")
def fit_forecast(series, horizon, train_end=None):
    s = series if train_end is None else series[:train_end]
    X = design(s.index, daily.index[0]); m = sm.GLM(s, X, family=sm.families.Poisson()).fit()
    fidx = pd.date_range(s.index[-1] + pd.Timedelta(days=1), periods=horizon); Xf = design(fidx, daily.index[0])
    pr = m.get_prediction(Xf).summary_frame(); mu = pr["mean"]
    # 80% interval: Poisson noise + parameter uncertainty by simulation
    se_log = (pr["mean_se"] / pr["mean"]).values
    draws = np.random.default_rng(0).normal(np.log(mu.values)[:, None], se_log[:, None], (horizon, 4000))
    sim = np.random.default_rng(1).poisson(np.exp(draws))
    return pd.DataFrame({"forecast": mu.values, "lo80": np.percentile(sim, 10, axis=1), "hi80": np.percentile(sim, 90, axis=1)}, index=fidx)
bt = {}
for c in list(daily.columns) + ["Total"]:
    s = daily.sum(axis=1) if c == "Total" else daily[c]
    fc = fit_forecast(s, H, train_end=s.index[-H - 1]); actual = s.iloc[-H:]
    bt[c] = dict(mape_pct=float(100 * np.mean(np.abs(fc.forecast.values - actual.values) / actual.values)),
                 wape_pct=float(100 * np.abs(fc.forecast.values - actual.values).sum() / actual.values.sum()),
                 coverage80_pct=float(100 * np.mean((actual.values >= fc.lo80.values) & (actual.values <= fc.hi80.values))))
res["forecast_backtest_14d"] = bt
fcs = {}
for c in list(daily.columns) + ["Total"]:
    s = daily.sum(axis=1) if c == "Total" else daily[c]; fcs[c] = fit_forecast(s, 28)
all_fc = pd.concat({c: d for c, d in fcs.items()}, names=["series", "date"]).reset_index()
all_fc.round(1).to_csv("outputs/night_demand_forecast_4w.csv", index=False)
tot = fcs["Total"]; wk = tot.groupby((tot.index - tot.index[0]).days // 7).agg(forecast=("forecast", "sum"), lo80=("lo80", "sum"), hi80=("hi80", "sum"))
res["forecast_weekly_total"] = wk.round(0).reset_index().to_dict("records")
res["forecast_by_city_4w"] = {c: float(fcs[c].forecast.sum()) for c in daily.columns}
res["forecast_last4w_actual"] = float(daily.sum(axis=1).iloc[-28:].sum())

# ---------------- charts ----------------
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(figsize=(8, 4.2)); keys = ["goods_margin", "delivery_fee", "rider", "packaging", "store"]; lab = ["22% goods\nmargin", "Delivery\nfee", "Rider", "Packaging", "Night store\ncost"]
for k, (off, nm, col) in enumerate([(-.2, "night", "#e4572e"), (.2, "day", "#2e86ab")]):
    w = res["waterfall"][nm]; vals = [w[x] for x in keys] + [w["cm"]]
    ax.bar(np.arange(6) + off, vals, width=.38, color=col, label=f"{nm} (CM {w['cm']:.1f}/order)")
ax.set_xticks(range(6)); ax.set_xticklabels(lab + ["Contribution\nmargin"]); ax.axhline(0, c="k", lw=.8); ax.legend(); ax.set_ylabel("INR per order")
ax.set_title("Per-order margin build-up since launch: night vs day"); plt.tight_layout(); plt.savefig("outputs/charts/margin_waterfall.png", dpi=150); plt.close()

fig, ax = plt.subplots(1, 2, figsize=(11, 4))
cmc = post[post.is_night].groupby("city").contribution_margin.mean().sort_values()
ax[0].barh(cmc.index, cmc.values, color=["#c0392b" if v < 0 else "#2e86ab" for v in cmc.values]); ax[0].set_title("Night CM per order by city (INR)")
for i, v in enumerate(cmc.values): ax[0].text(v, i, f" {v:.1f}", va="center")
b = pd.DataFrame(res["breakeven_by_city"]); x = np.arange(len(b))
ax[1].bar(x - .2, b.orders_per_store_night, .4, label="Actual", color="#e4572e"); ax[1].bar(x + .2, b.breakeven_orders_per_store_night, .4, label="Break-even", color="#555")
ax[1].set_xticks(x); ax[1].set_xticklabels(b.city); ax[1].set_title("Night orders per store-night: actual vs break-even"); ax[1].legend()
plt.tight_layout(); plt.savefig("outputs/charts/night_cm_city_breakeven.png", dpi=150); plt.close()

fig, ax = plt.subplots(figsize=(9, 4)); s = daily.sum(axis=1)
ax.plot(s.index, s.values, c="#333", lw=1, label="Actual (daily night orders)"); ax.plot(tot.index, tot.forecast, c="#e4572e", label="4-week forecast")
ax.fill_between(tot.index, tot.lo80, tot.hi80, color="#e4572e", alpha=.2, label="80% interval"); ax.legend(); ax.set_title("Night demand forecast (all cities)")
plt.tight_layout(); plt.savefig("outputs/charts/night_forecast.png", dpi=150); plt.close()

json.dump(res, open("outputs/economics_results.json", "w"), indent=1, default=lambda o: float(o) if isinstance(o, (np.floating, np.integer)) else str(o))
print(json.dumps({k: res[k] for k in ["waterfall", "cm_by_band", "breakeven_by_city", "breakeven_total", "sensitivity_night_cm", "sensitivity_day_cm_refund_full", "bonus_day_demand", "bonus_dose", "forecast_backtest_14d", "forecast_weekly_total", "forecast_by_city_4w", "forecast_last4w_actual"]}, indent=1, default=float))
