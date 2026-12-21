"""M4: experiment readout (free night delivery vs control). Run after run_pipeline.py."""
import json, numpy as np, pandas as pd
from scipy import stats
import statsmodels.formula.api as smf
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

rng = np.random.default_rng(42)
f = pd.read_parquet("data/processed/order_fact.parquet")
u = pd.read_parquet("data/processed/experiment_users.parquet")
LAUNCH = pd.Timestamp("2026-09-28")
res = {}

# ---------------- user-level table ----------------
post = f[f.since_launch]; pre = f[~f.since_launch]
night = post[post.is_night].copy()
night["var_margin"] = night.net_revenue - night.rider_cost - night.packaging_cost   # before fixed store cost
g = lambda d, **k: d.groupby("customer_id").agg(**k)
U = u.set_index("customer_id")
U = U.join(g(night, n_night=("order_id", "count"), night_gmv=("gmv", "sum"), night_vm=("var_margin", "sum"),
             night_net_rev=("net_revenue", "sum"), night_refund=("refund_amount", "sum")))
U = U.join(g(post[~post.is_night], n_day=("order_id", "count"), day_gmv=("gmv", "sum")))
U = U.join(g(pre, pre_orders=("order_id", "count"), pre_gmv=("gmv", "sum")))
for c in ["n_night", "night_gmv", "night_vm", "night_net_rev", "night_refund", "n_day", "day_gmv", "pre_orders", "pre_gmv"]:
    U[c] = U[c].fillna(0)
U["converted"] = (U.n_night > 0).astype(int)
U["tenure_days"] = (LAUNCH - pd.to_datetime(U.signup_date)).dt.days
U["trt"] = (U.experiment_group == "free_delivery").astype(int)
T, C = U[U.trt == 1], U[U.trt == 0]

# ---------------- 1. randomisation checks ----------------
chk = {}
n1, n0 = len(T), len(C)
chi = stats.chisquare([n1, n0], [(n1 + n0) / 2] * 2)
chk["SRM (50/50 expected)"] = dict(free=n1, control=n0, p=chi.pvalue)
ct = pd.crosstab(U.city, U.experiment_group)
chk["City mix (chi-square)"] = dict(p=stats.chi2_contingency(ct)[1], table=ct.to_dict())
def bal(col, label):
    a, b = T[col], C[col]
    smd = (a.mean() - b.mean()) / np.sqrt((a.var() + b.var()) / 2)
    chk[label] = dict(free_mean=a.mean(), control_mean=b.mean(), smd=smd, p=stats.ttest_ind(a, b, equal_var=False).pvalue)
bal("tenure_days", "Customer tenure at launch (days)")
bal("pre_orders", "Pre-launch orders per user (8 wks)")
bal("pre_gmv", "Pre-launch GMV per user")
U["pre_aov"] = (U.pre_gmv / U.pre_orders.replace(0, np.nan)); U["pre_aov"] = U.pre_aov.fillna(U.pre_aov.mean()); T, C = U[U.trt == 1], U[U.trt == 0]
bal("pre_aov", "Pre-launch AOV")
res["randomisation"] = chk

# ---------------- helpers ----------------
def boot_ratio(num, den, B=3000):
    """user-level bootstrap CI for (mean_T/mean_C - 1) and for the difference of means."""
    t_idx, c_idx = np.where(U.trt == 1)[0], np.where(U.trt == 0)[0]
    x, d = U[num].values, (U[den].values if den else np.ones(len(U)))
    lifts, diffs = [], []
    for _ in range(B):
        ti, ci = rng.choice(t_idx, len(t_idx)), rng.choice(c_idx, len(c_idx))
        mt, mc = x[ti].sum() / d[ti].sum(), x[ci].sum() / d[ci].sum()
        lifts.append(mt / mc - 1 if mc else np.nan); diffs.append(mt - mc)
    return np.nanpercentile(lifts, [2.5, 97.5]), np.percentile(diffs, [2.5, 97.5])

def mean_diff(col, label, dec=4):
    a, b = T[col], C[col]; d = a.mean() - b.mean()
    t = stats.ttest_ind(a, b, equal_var=False); se = np.sqrt(a.var() / len(a) + b.var() / len(b))
    lift_ci, _ = boot_ratio(col, None)
    return dict(metric=label, free=a.mean(), control=b.mean(), diff=d, diff_ci=[d - 1.96 * se, d + 1.96 * se],
                lift_pct=100 * (a.mean() / b.mean() - 1), lift_ci_pct=[100 * lift_ci[0], 100 * lift_ci[1]], p=t.pvalue)

# ---------------- 2. effects (since launch, 8 weeks) ----------------
eff = []
eff.append(mean_diff("n_night", "Night orders per assigned user (frequency)"))
# conversion
p1, p0 = T.converted.mean(), C.converted.mean(); se = np.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
z = (p1 - p0) / np.sqrt(((T.converted.sum() + C.converted.sum()) / (n1 + n0)) * (1 - (T.converted.sum() + C.converted.sum()) / (n1 + n0)) * (1 / n1 + 1 / n0))
lc, _ = boot_ratio("converted", None)
eff.append(dict(metric="Night conversion (share of users with >=1 night order)", free=p1, control=p0, diff=p1 - p0,
                diff_ci=[p1 - p0 - 1.96 * se, p1 - p0 + 1.96 * se], lift_pct=100 * (p1 / p0 - 1),
                lift_ci_pct=[100 * lc[0], 100 * lc[1]], p=2 * (1 - stats.norm.cdf(abs(z)))))
# frequency among converters (conditional -> descriptive only)
a, b = T[T.converted == 1].n_night, C[C.converted == 1].n_night
eff.append(dict(metric="Night orders per CONVERTING user (conditional, descriptive)", free=a.mean(), control=b.mean(),
                diff=a.mean() - b.mean(), diff_ci=[np.nan, np.nan], lift_pct=100 * (a.mean() / b.mean() - 1), lift_ci_pct=[np.nan, np.nan],
                p=stats.ttest_ind(a, b, equal_var=False).pvalue))
# AOV: ratio estimator with user-cluster bootstrap
aov_t, aov_c = T.night_gmv.sum() / T.n_night.sum(), C.night_gmv.sum() / C.n_night.sum()
lc, dc = boot_ratio("night_gmv", "n_night")
eff.append(dict(metric="Night AOV (GMV per order, user-clustered bootstrap)", free=aov_t, control=aov_c, diff=aov_t - aov_c,
                diff_ci=list(dc), lift_pct=100 * (aov_t / aov_c - 1), lift_ci_pct=[100 * lc[0], 100 * lc[1]],
                p=2 * min(np.mean(np.random.default_rng(1).normal(aov_t - aov_c, (dc[1] - dc[0]) / 3.92, 20000) < 0), 0.5)))
eff.append(mean_diff("night_vm", "Night variable margin per assigned user (INR; excl. fixed store cost)", 2))
eff.append(mean_diff("night_gmv", "Night GMV per assigned user (INR)", 2))
eff.append(mean_diff("n_day", "DAY orders per assigned user (spill-over / cannibalisation)"))
res["effects"] = eff

# margin per order by group
res["margin_per_order_by_group"] = {
    k: dict(orders=int(d.n_night.sum()), var_margin_per_order=d.night_vm.sum() / d.n_night.sum(),
            net_rev_per_order=d.night_net_rev.sum() / d.n_night.sum(), fee_per_order=25.0 if k == "control" else 0.0)
    for k, d in [("free_delivery", T), ("control", C)]}

# ---------------- 3. novelty effect: lift by week ----------------
night["wk"] = ((night.ts_ist - LAUNCH).dt.days // 7) + 1
users_n = U.trt.value_counts()
wk = night.groupby(["wk", "experiment_group"]).size().unstack().fillna(0)
wk["opu_free"] = wk.free_delivery / users_n[1]; wk["opu_ctrl"] = wk.control / users_n[0]
wk["lift_pct"] = 100 * (wk.opu_free / wk.opu_ctrl - 1)
# CI for weekly lift via user-level bootstrap on weekly counts
ci = []
for w in wk.index:
    cnt = night[night.wk == w].groupby("customer_id").size().reindex(U.index).fillna(0).values
    ti, ci_ = np.where(U.trt == 1)[0], np.where(U.trt == 0)[0]
    L = []
    for _ in range(1500):
        a_, b_ = rng.choice(ti, len(ti)), rng.choice(ci_, len(ci_)); L.append(cnt[a_].mean() / cnt[b_].mean() - 1)
    ci.append(np.percentile(L, [2.5, 97.5]) * 100)
wk["lift_lo"], wk["lift_hi"] = np.array(ci).T
res["weekly"] = wk.reset_index().to_dict("records")

# new vs repeat in treatment: weekly first-time night orderers
first = night.sort_values("ts_ist").drop_duplicates("customer_id")[["customer_id", "wk", "experiment_group"]]
res["first_night_order_by_week"] = first.groupby(["wk", "experiment_group"]).size().unstack().fillna(0).reset_index().to_dict("records")

# panel regression: user-week counts ~ trt * week (cluster-robust by user)
panel = pd.DataFrame({"customer_id": np.repeat(U.index.values, 8), "wk": np.tile(np.arange(1, 9), len(U))})
panel = panel.merge(night.groupby(["customer_id", "wk"]).size().rename("y").reset_index(), how="left", on=["customer_id", "wk"]).fillna({"y": 0})
panel["trt"] = panel.customer_id.map(U.trt)
panel["code"] = pd.factorize(panel.customer_id)[0]
m = smf.ols("y ~ trt * wk", data=panel).fit(cov_type="cluster", cov_kwds={"groups": panel.code})
res["trend_regression"] = dict(trt_week1_effect=m.params["trt"], trt_x_week=m.params["trt:wk"], trt_x_week_ci=list(m.conf_int().loc["trt:wk"]),
                               trt_x_week_p=m.pvalues["trt:wk"], control_weekly_mean=panel[panel.trt == 0].y.mean())
# early vs late and steady state (weeks 5-8)
def window(ws, label):
    sub = night[night.wk.isin(ws)]; cnt = sub.groupby("customer_id").size().reindex(U.index).fillna(0)
    a_, b_ = cnt[U.trt == 1], cnt[U.trt == 0]; d = a_.mean() - b_.mean(); se = np.sqrt(a_.var() / len(a_) + b_.var() / len(b_))
    return dict(window=label, free=a_.mean(), control=b_.mean(), lift_pct=100 * (a_.mean() / b_.mean() - 1),
                lift_ci_pct=[100 * (d - 1.96 * se) / b_.mean(), 100 * (d + 1.96 * se) / b_.mean()], p=stats.ttest_ind(a_, b_, equal_var=False).pvalue)
res["windows"] = [window([1, 2], "Weeks 1-2"), window([3, 4], "Weeks 3-4"), window([5, 6], "Weeks 5-6"), window([7, 8], "Weeks 7-8"), window([5, 6, 7, 8], "Weeks 5-8 (steady state)")]

# ---------------- 4. economics of rolling out ----------------
ss = res["windows"][-1]
vm_c = res["margin_per_order_by_group"]["control"]["var_margin_per_order"]; vm_f = res["margin_per_order_by_group"]["free_delivery"]["var_margin_per_order"]
res["breakeven"] = dict(
    var_margin_control_per_order=vm_c, var_margin_free_per_order=vm_f,
    lift_needed_to_break_even_on_variable_margin_pct=100 * (vm_c / vm_f - 1),
    observed_pooled_lift_pct=res["effects"][0]["lift_pct"], steady_state_lift_pct=ss["lift_pct"])

# ---------------- chart ----------------
fig, ax = plt.subplots(1, 2, figsize=(11, 4))
ax[0].plot(wk.index, wk.opu_free, "o-", c="#e4572e", label="Free delivery"); ax[0].plot(wk.index, wk.opu_ctrl, "o-", c="#2e86ab", label="Control")
ax[0].set_title("Night orders per assigned user, by week since launch"); ax[0].set_xlabel("Week since launch"); ax[0].legend(); ax[0].grid(alpha=.3)
ax[1].errorbar(wk.index, wk.lift_pct, yerr=[wk.lift_pct - wk.lift_lo, wk.lift_hi - wk.lift_pct], fmt="o-", c="#e4572e", capsize=3)
ax[1].axhline(0, c="k", lw=.8); ax[1].set_title("Weekly lift of free delivery vs control (95% CI)"); ax[1].set_xlabel("Week since launch"); ax[1].set_ylabel("% lift"); ax[1].grid(alpha=.3)
plt.tight_layout(); plt.savefig("outputs/charts/experiment_novelty.png", dpi=150); plt.close()

json.dump(res, open("outputs/experiment_results.json", "w"), indent=1, default=lambda o: float(o) if isinstance(o, (np.floating, np.integer)) else str(o))
U.reset_index().to_parquet("data/processed/experiment_user_outcomes.parquet")

print(json.dumps(res["randomisation"], indent=1, default=float))
for e in eff: print({k: (np.round(v, 4) if not isinstance(v, (list, str)) else (np.round(v, 4).tolist() if isinstance(v, list) else v)) for k, v in e.items()})
print(wk.round(3)); print(json.dumps(res["trend_regression"], indent=1, default=float)); 
for w in res["windows"]: print(w)
print(json.dumps(res["margin_per_order_by_group"], indent=1)); print(json.dumps(res["breakeven"], indent=1))
