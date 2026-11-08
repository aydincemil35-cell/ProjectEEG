"""Power of the v4.2 confirmatory test and its alternatives (simulation; seeds fixed)."""
import sys, numpy as np, pandas as pd
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "code"))
import stats as S
from scipy.stats import norm

def sim(n_list, theta, tau2, sd, nsim, seed, alpha1=0.025):
    rng = np.random.default_rng(seed)
    k = len(n_list); zc = norm.ppf(1 - alpha1)
    rej = {"RE_HKSJ": 0, "signflip_dataset_weights": 0, "signflip_subject_weights": 0}
    for _ in range(nsim):
        th = theta + rng.normal(0, np.sqrt(tau2), k)
        g = [th[j] + rng.normal(0, sd, n_list[j]) for j in range(k)]
        means = np.array([x.mean() for x in g]); ses = np.array([x.std(ddof=1) / np.sqrt(len(x)) for x in g])
        hk = S.dersimonian_laird_meta(means, ses)
        rej["RE_HKSJ"] += (hk["hksj_p_val"] < 2 * alpha1) and hk["pooled"] > 0
        # sign-flip tests: normal approximation of the flip distribution (variance sum w^2 x^2), accurate for N ~ 100
        T = means.mean(); V = sum((x ** 2).sum() / len(x) ** 2 for x in g) / k ** 2
        rej["signflip_dataset_weights"] += T / np.sqrt(V) > zc
        allx = np.concatenate(g); T2 = allx.mean(); V2 = (allx ** 2).sum() / len(allx) ** 2
        rej["signflip_subject_weights"] += T2 / np.sqrt(V2) > zc
    return {m: r / nsim for m, r in rej.items()}

rows = []
designs = [("K=3: Weibo2014 10, Brandl2020 16, Stieger2021 62 (expected)", [10, 16, 62]),
           ("K=4: the three above + Chang2025 28 (if it passes the probe)", [10, 16, 28, 62]),
           ("K=2: without Stieger2021", [10, 16])]
seed = 1
for dname, nl in designs:
    for theta in (1.4, 1.0, 0.7, 0.0):
        for sd in (3.0, 4.0):
            r = sim(nl, theta, 0.25, sd, 5000, seed); seed += 1
            rows.append({"Design": dname, "True_theta_pp": theta, "Tau2": 0.25, "Within_SD_pp": sd, **r})
df = pd.DataFrame(rows)
df.to_csv(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "power_simulation.csv"), index=False)
pd.set_option("display.width", 220)
print(df.round(3).to_string())
