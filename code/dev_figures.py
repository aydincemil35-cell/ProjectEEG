"""
ProjectEEG v4.3 - figures of the development study, drawn only from the H_*.csv tables (same style as figures.py).

  FigH1  value of the calibration labels (S1) per model, pool a: estimate with 95% CI and prediction interval
  FigH2  CausalTTEA (protocol C), master ensemble and single models: C2 and C4 per dataset with the pooled estimate
  FigH3  calibration budget (S5): FT - ZS at 10, 20 and 40 calibration trials
"""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config import CONFIG, M_FBCSP, M_TS, M_DANN, M_ENS2, M_ENS3, M_MASTER, M_SIMPLE, M_FBCSP_GATED, M_TS_GATED  # noqa: E402
from figures import PALETTE, INK2, MODEL_STYLE, _style, _tbl, _save, _zero, _legend_below  # noqa: E402

STYLE = dict(MODEL_STYLE)
STYLE.update({M_MASTER: (PALETTE[6], "P"), M_SIMPLE: (PALETTE[5], "d"), M_FBCSP_GATED: (PALETTE[0], "x"),
              M_TS_GATED: (PALETTE[1], "x")})


def figH1_label_value(con):
    s1 = con[(con["Pool"] == "a") & (con["Contrast"] == "S1")]
    if len(s1) == 0:
        return []
    fig, ax = plt.subplots(figsize=(7.0, 0.42 * len(s1) + 1.2))
    for i, (_, r) in enumerate(s1.iloc[::-1].iterrows()):
        col, mk = STYLE.get(r["Model"], (INK2, "o"))
        if np.isfinite(r.get("RE_PI_Lo", np.nan)):
            ax.plot([r["RE_PI_Lo"], r["RE_PI_Hi"]], [i, i], color=col, linewidth=0.8, alpha=0.45)
        ax.plot([r["CI_Lo"], r["CI_Hi"]], [i, i], color=col, linewidth=2.2)
        ax.plot(r["Estimate_pp"], i, marker=mk, color=col, markersize=6, linestyle="none")
    ax.set_yticks(range(len(s1)))
    ax.set_yticklabels(list(s1["Model"])[::-1])
    _zero(ax)
    ax.set_xlabel("FT − ZS balanced accuracy (pp): estimate, 95% CI (thick), prediction interval (thin)")
    ax.set_title("Value of the 20 calibration labels, pool a (development evidence)")
    return _save(fig, "FigH1_label_value")


def figH2_cttea(con, by_ds):
    rows = by_ds[(by_ds["Pool"] == "a") & by_ds["Contrast"].isin(["C2", "C4"])] if len(by_ds) else by_ds
    if len(rows) == 0:
        return []
    models = [m for m in (M_FBCSP, M_TS, M_DANN, M_MASTER) if m in set(rows["Model"])]
    datasets = list(dict.fromkeys(rows["Dataset"]))
    fig, axes = plt.subplots(1, 2, figsize=(9.0, 0.5 * len(datasets) + 1.8), sharey=True)
    margin = float(CONFIG["V43"]["stats"]["ni_margin_pp"])
    for ax, code, title in ((axes[0], "C2", "C2: ZS CausalTTEA − ZS static"),
                            (axes[1], "C4", "C4: ZS CausalTTEA − FT static")):
        for j, m in enumerate(models):
            col, mk = STYLE.get(m, (INK2, "o"))
            off = (j - (len(models) - 1) / 2.0) * 0.16
            sub = rows[(rows["Contrast"] == code) & (rows["Model"] == m)]
            ys = [datasets.index(d) + off for d in sub["Dataset"]]
            ax.plot(sub["Mean_pp"], ys, marker=mk, color=col, linestyle="none", markersize=5, label=m)
            pooled = con[(con["Pool"] == "a") & (con["Contrast"] == code) & (con["Model"] == m)]
            if len(pooled):
                r = pooled.iloc[0]
                y0 = len(datasets) + 0.6 + off
                ax.plot([r["CI_Lo"], r["CI_Hi"]], [y0, y0], color=col, linewidth=2.0)
                ax.plot(r["Estimate_pp"], y0, marker=mk, color=col, markersize=6)
        _zero(ax)
        if code == "C4":
            ax.axvline(-margin, color=INK2, linewidth=0.8, linestyle="--")
        ax.set_title(title)
        ax.set_xlabel("pp (dataset means; pooled estimate with 95% CI at the top)")
    axes[0].set_yticks(list(range(len(datasets))) + [len(datasets) + 0.6])
    axes[0].set_yticklabels(datasets + ["mean of datasets"])
    _legend_below(axes[0], ncol=4)
    return _save(fig, "FigH2_causal_alignment")


def figH3_budget(con):
    s5 = con[(con["Pool"] == "a") & (con["Contrast"] == "S5")] if len(con) else con
    if len(s5) == 0:
        return []
    fig, ax = plt.subplots(figsize=(5.5, 3.6))
    for m, g in s5.groupby("Model", sort=False):
        col, mk = STYLE.get(m, (INK2, "o"))
        g = g.sort_values("Budget")
        ax.errorbar(g["Budget"], g["Estimate_pp"], yerr=[g["Estimate_pp"] - g["CI_Lo"], g["CI_Hi"] - g["Estimate_pp"]],
                    color=col, marker=mk, capsize=3, label=m)
    _zero(ax, vertical=False)
    ax.set_xlabel("calibration trials")
    ax.set_ylabel("FT − ZS (pp), 95% CI")
    ax.set_title("Calibration budget, pool a, replicate 1")
    _legend_below(ax, ncol=2)
    return _save(fig, "FigH3_budget")


def make_dev_figures():
    _style()
    con, by_ds = _tbl("H_contrasts"), _tbl("H_contrasts_by_dataset")
    saved = []
    for name, job in (("FigH1", lambda: figH1_label_value(con)), ("FigH2", lambda: figH2_cttea(con, by_ds)),
                      ("FigH3", lambda: figH3_budget(con))):
        try:
            if len(con):
                saved.extend(job())
        except Exception as e:
            print(f" [warn] {name} could not be drawn: {type(e).__name__}: {e}")
            plt.close("all")
    return saved
