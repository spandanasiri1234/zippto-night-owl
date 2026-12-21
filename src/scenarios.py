"""Decision scenarios (8-week basis, since launch) built from the randomised arms. Run after experiment.py."""
import json, numpy as np, pandas as pd
f = pd.read_parquet("data/processed/order_fact.parquet"); U = pd.read_parquet("data/processed/experiment_user_outcomes.parquet")
nt = f[f.since_launch & f.is_night].copy(); nt["vm"] = nt.net_revenue - nt.rider_cost - nt.packaging_cost
STORE = 2300 * 4 * nt.order_date.nunique()            # per city, 4 night stores x 56 nights
rows = []
for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
    users = U[U.city == c]; n_u = len(users)
    ctrl, free = nt[(nt.city == c) & (nt.experiment_group == "control")], nt[(nt.city == c) & (nt.experiment_group == "free_delivery")]
    uc, uf = (users.experiment_group == "control").sum(), (users.experiment_group == "free_delivery").sum()
    # steady-state (weeks 5-8) free-arm rate for the 'free for all' case
    wk = ((nt.ts_ist - pd.Timestamp("2026-09-28")).dt.days // 7) + 1
    free_ss = nt[(nt.city == c) & (nt.experiment_group == "free_delivery") & (wk >= 5)]
    ctrl_ss = nt[(nt.city == c) & (nt.experiment_group == "control") & (wk >= 5)]
    o_c, o_f = len(ctrl) / uc * n_u, len(free) / uf * n_u                # night orders if ALL users in that arm
    vm_c, vm_f = ctrl.vm.mean(), free.vm.mean()
    # observed mix (as run)
    obs = nt[nt.city == c]
    rows.append(dict(city=c, status_quo=obs.vm.sum() - STORE,
                     fee25_for_all=o_c * vm_c - STORE, free_for_all_8wk_avg=o_f * vm_f - STORE,
                     free_for_all_steady_state=2 * (len(free_ss) / uf * n_u) * vm_f - STORE,
                     fee25_for_all_steady_state=2 * (len(ctrl_ss) / uc * n_u) * vm_c - STORE,
                     shut_nights=0.0, orders_status_quo=len(obs), orders_fee25=o_c, orders_free=o_f))
S = pd.DataFrame(rows); tot = S.drop(columns="city").sum(); tot["city"] = "Total"; S = pd.concat([S, tot.to_frame().T], ignore_index=True)
S["best_option"] = S[["status_quo", "fee25_for_all", "free_for_all_steady_state", "shut_nights"]].astype(float).idxmax(axis=1)
S.round(0).to_csv("outputs/decision_scenarios.csv", index=False)
print(S.round(0).to_string(index=False))
json.dump(S.round(0).to_dict("records"), open("outputs/decision_scenarios.json", "w"), indent=1, default=str)
