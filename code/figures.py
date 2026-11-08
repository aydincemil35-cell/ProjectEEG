"""
ProjectEEG v4.2 - figures (PNG at 200 dpi + PDF), drawn only from the CSV tables in results/tables/.

Style: one fixed colour per model (validated categorical palette, colour-blind safe on adjacent pairs),
a marker shape per model as a second cue, thin marks, light solid grid. No annotation contains a
number that is not read from a table.
"""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config import PATHS, CONFIG, PRIMARY_MODELS, M_FBCSP, M_TS, M_DANN, M_ENS2, M_ENS3, SCEN_CORE5, SCEN_ALL7  # noqa: E402

PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
MODEL_STYLE = {M_FBCSP: (PALETTE[0], "o"), M_TS: (PALETTE[1], "s"), M_DANN: (PALETTE[2], "D"),
               M_ENS2: (PALETTE[3], "^"), M_ENS3: (PALETTE[4], "v")}
# Cross-dataset models: colour follows the model in every panel
E_COLORS = {"FBCSP": PALETTE[0], "TS-LDA": PALETTE[1], "EEGNet-DANN": PALETTE[2],
            "EEGNet-DANN, logit-centred zero-shot": PALETTE[5], "EEGNet (no GRL)": PALETTE[6],
            "EEGNet-DANN features, within-subject 5-fold probe": PALETTE[7],
            "Ensemble FBCSP+TS+DANN (fixed weights)": PALETTE[4]}


def _legend_below(ax, ncol=3, **kw):
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=ncol, **kw)


def _style():
    plt.rcParams.update({
        "font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9, "xtick.labelsize": 8, "ytick.labelsize": 8,
        "legend.fontsize": 8, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
        "axes.grid": True, "grid.color": GRID, "grid.linestyle": "-", "grid.linewidth": 0.6, "axes.axisbelow": True,
        "figure.facecolor": "white", "axes.facecolor": SURFACE, "axes.spines.top": False, "axes.spines.right": False,
        "lines.linewidth": 1.6, "legend.frameon": False, "savefig.facecolor": "white",
    })


def _tbl(name):
    from stages import read_csv_safe
    return read_csv_safe(os.path.join(PATHS["tables"], f"{name}.csv"))


def _save(fig, name):
    os.makedirs(PATHS["figures"], exist_ok=True)
    out = []
    for ext in ("png", "pdf"):
        p = os.path.join(PATHS["figures"], f"{name}.{ext}")
        fig.savefig(p, dpi=200, bbox_inches="tight")
        out.append(p)
    plt.close(fig)
    return out


def _zero(ax, vertical=True):
    (ax.axvline if vertical else ax.axhline)(0.0, color=INK2, linewidth=0.9, zorder=1)


def fig1_meta(master, b1):
    if len(master) == 0 or len(b1) == 0:
        return []
    datasets = sorted(master["Dataset"].unique())
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.0, 5.6), gridspec_kw={"width_ratios": [1.25, 1.0]})
    n_m = len(PRIMARY_MODELS)
    offs = np.linspace(-0.32, 0.32, n_m)
    for j, m in enumerate(PRIMARY_MODELS):
        col, mk = MODEL_STYLE[m]
        sub = master[master["Model"] == m].set_index("Dataset").reindex(datasets)
        y = np.arange(len(datasets)) + offs[j]
        ax1.errorbar(sub["Delta_Mean_pp"], y, xerr=[sub["Delta_Mean_pp"] - sub["Delta_CI_Lo"], sub["Delta_CI_Hi"] - sub["Delta_Mean_pp"]],
                     fmt=mk, color=col, ecolor=col, elinewidth=1.0, capsize=0, markersize=4.5, label=m)
    n_by_ds = master.groupby("Dataset")["N_Subjects"].first()
    ax1.set_yticks(np.arange(len(datasets)))
    ax1.set_yticklabels([f"{d} (n={int(n_by_ds[d])})" for d in datasets])
    ax1.invert_yaxis()
    _zero(ax1)
    ax1.set_xlabel("Δ = fine-tuned − zero-shot balanced accuracy (pp), 95% bootstrap CI")
    ax1.set_title("A. Per-dataset personalisation effect", loc="left")
    _legend_below(ax1, ncol=3)

    rows = []
    for m in PRIMARY_MODELS:
        for scen in (SCEN_CORE5, SCEN_ALL7):
            r = b1[(b1["Scenario"] == scen) & (b1["Model"] == m)]
            if len(r):
                rows.append((m, scen, r.iloc[0]))
    sesoi = float(CONFIG["STATS"].get("sesoi_pp", 2.0))
    ax2.axvspan(-sesoi, sesoi, color=GRID, alpha=0.6, linewidth=0, zorder=0)
    for i, m in enumerate(PRIMARY_MODELS):
        col, mk = MODEL_STYLE[m]
        for scen, dy, filled in ((SCEN_CORE5, -0.15, True), (SCEN_ALL7, 0.15, False)):
            r = [x for x in rows if x[0] == m and x[1] == scen]
            if not r:
                continue
            r = r[0][2]
            if "PI_Lo" in r.index and pd.notna(r["PI_Lo"]):
                ax2.plot([r["PI_Lo"], r["PI_Hi"]], [i + dy, i + dy], color=col, linewidth=0.8, alpha=0.45, zorder=1)
            ax2.errorbar([r["Meta_Delta_pp"]], [i + dy], xerr=[[r["Meta_Delta_pp"] - r["HKSJ_CI_Lo"]], [r["HKSJ_CI_Hi"] - r["Meta_Delta_pp"]]],
                         fmt=mk, color=col, ecolor=col, mfc=col if filled else "white", mec=col, elinewidth=1.2, capsize=0, markersize=6)
            x_lab = max(r["HKSJ_CI_Hi"], r["PI_Hi"]) if ("PI_Hi" in r.index and pd.notna(r["PI_Hi"])) else r["HKSJ_CI_Hi"]
            ax2.annotate(f"Holm p={r['HKSJ_Holm_p']:.3f}", xy=(x_lab, i + dy), xytext=(4, 0), textcoords="offset points",
                         va="center", fontsize=7, color=INK2)
    ax2.set_yticks(np.arange(len(PRIMARY_MODELS)))
    ax2.set_yticklabels(PRIMARY_MODELS)
    ax2.invert_yaxis()
    _zero(ax2)
    k5 = b1[b1["Scenario"] == SCEN_CORE5]["k_Datasets"].max()
    k7 = b1[b1["Scenario"] == SCEN_ALL7]["k_Datasets"].max()
    ax2.plot([], [], "o", color=INK2, label=f"{SCEN_CORE5} (k={int(k5)}), primary")
    ax2.plot([], [], "o", color=INK2, mfc="white", label=f"{SCEN_ALL7} (k={int(k7)})")
    ax2.plot([], [], color=INK2, linewidth=0.8, alpha=0.45, label="95% prediction interval (new dataset)")
    ax2.fill_between([], [], [], color=GRID, alpha=0.6, label=f"±{sesoi:g} pp (smallest effect of interest)")
    _legend_below(ax2, ncol=2)
    ax2.set_xlabel("Pooled Δ (pp), random effects with HKSJ 95% CI")
    ax2.set_title("B. Meta-analysis (Holm across the 5 models)", loc="left")
    sub_b = b1[b1["Scenario"].isin([SCEN_CORE5, SCEN_ALL7])]
    hi_cols = [c for c in ("HKSJ_CI_Hi", "PI_Hi") if c in sub_b.columns]
    lo_cols = [c for c in ("HKSJ_CI_Lo", "PI_Lo") if c in sub_b.columns]
    xmax = float(np.nanmax(sub_b[hi_cols].to_numpy(dtype=float)))
    xmin = float(np.nanmin(sub_b[lo_cols].to_numpy(dtype=float)))
    ax2.set_xlim(min(xmin, 0.0) - 0.3, xmax + 0.45 * (xmax - min(xmin, 0.0)) + 0.3)
    fig.tight_layout()
    return _save(fig, "Fig1_meta_analysis")


def fig2_curve(curve, diffs):
    if len(curve) == 0:
        return []
    ds_list = list(dict.fromkeys(curve["Dataset"]))
    models = list(dict.fromkeys(curve["Model"]))
    fig, axes = plt.subplots(2, len(ds_list), figsize=(6.4 * len(ds_list), 8.2), squeeze=False, gridspec_kw={"height_ratios": [1.2, 1.0]})
    markers = ["o", "^", "s", "D", "v", "P"]
    comp_cols = {c: PALETTE[5 + i] for i, c in enumerate(diffs["Comparison"].unique())} if len(diffs) else {}
    for j, ds in enumerate(ds_list):
        ax, axb = axes[0, j], axes[1, j]
        sub = curve[curve["Dataset"] == ds]
        for i, m in enumerate(models):
            g = sub[sub["Model"] == m].sort_values("Calib_Trials")
            if len(g):
                ax.plot(g["Calib_Trials"], g["FT_BAcc_Mean"], marker=markers[i % len(markers)], color=PALETTE[i], markersize=4.5, label=m)
        n_sub = int(sub["N_Subjects"].max())
        ev_lo, ev_hi = int(sub["Eval_Trials_Min"].min()), int(sub["Eval_Trials_Max"].max())
        ev = f"{ev_lo}" if ev_lo == ev_hi else f"{ev_lo}-{ev_hi}"
        ax.set_title(f"{chr(65 + j)}. {ds}: accuracy on the fixed evaluation trials (n={n_sub}, {ev} eval trials)", loc="left", fontsize=9)
        ax.set_xlabel("Calibration trials used")
        ax.set_ylabel("Balanced accuracy (%)")
        ax.set_xticks(sorted(sub["Calib_Trials"].unique()))
        ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize=7)
        d = diffs[diffs["Dataset"] == ds] if len(diffs) else pd.DataFrame()
        _zero(axb, vertical=False)
        for comp, g in (d.groupby("Comparison", sort=False) if len(d) else []):
            g = g.sort_values("Calib_Trials")
            axb.plot(g["Calib_Trials"], g["Diff_pp"], marker="o", markersize=4, color=comp_cols[comp], label=comp)
            axb.fill_between(g["Calib_Trials"], g["CI_Lo"], g["CI_Hi"], color=comp_cols[comp], alpha=0.15, linewidth=0)
        axb.set_title(f"{chr(65 + len(ds_list) + j)}. {ds}: paired differences, 95% bootstrap CI", loc="left", fontsize=9)
        axb.set_xlabel("Calibration trials used")
        axb.set_ylabel("Difference in fine-tuned accuracy (pp)")
        axb.set_xticks(sorted(sub["Calib_Trials"].unique()))
        axb.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize=7)
    fig.tight_layout()
    return _save(fig, "Fig2_calibration_curve")


def fig3_scatter(df_subj, b2):
    if len(df_subj) == 0:
        return []
    models = [M_FBCSP, M_TS, M_ENS3]
    fig, axes = plt.subplots(1, len(models), figsize=(15.5, 5.2))
    for ax, m in zip(axes, models):
        g = df_subj[df_subj["Model"] == m]
        if len(g) == 0:
            continue
        zs, ft = g["Zero_Shot_BAcc"].to_numpy() * 100.0, g["Fine_Tuned_BAcc"].to_numpy() * 100.0
        col, mk = MODEL_STYLE[m]
        lo = float(min(zs.min(), ft.min(), 40.0))
        ax.plot([lo, 100], [lo, 100], color=INK2, linewidth=0.9, label="FT = ZS")
        ax.plot([lo, 100], [lo - 2, 98], color=PALETTE[7], linewidth=0.8, label="FT = ZS − 2 pp")
        small = g["Eval_Trials"].to_numpy() < 100
        ax.scatter(zs[small], ft[small], s=14, color=col, alpha=0.45, linewidths=0, label="subjects with < 100 eval trials")
        ax.scatter(zs[~small], ft[~small], s=18, facecolors="white", edgecolors=col, linewidths=1.0, label="subjects with ≥ 100 eval trials")
        r_all = b2[(b2["Model"] == m) & (b2["Subset"] == "All datasets")] if len(b2) else pd.DataFrame()
        if len(r_all):
            r = r_all.iloc[0]
            ax.text(0.03, 0.97, f"> 2 pp loss: {r['Observed_Loss_GT_2pp_Pct']:.1f}% of subjects\n"
                                f"expected with no true effect: {r['Null_Expected_Loss_GT_2pp_Pct']:.1f}%",
                    transform=ax.transAxes, va="top", fontsize=7.5, color=INK)
        ax.set_xlim(lo, 100)
        ax.set_ylim(lo, 100)
        ax.set_xlabel("Zero-shot balanced accuracy (%)")
        ax.set_ylabel("Fine-tuned balanced accuracy (%)")
        ax.set_title(f"{m}: N={len(g)}, mean Δ={np.mean(ft - zs):+.2f} pp", loc="left")
        _legend_below(ax, ncol=2, fontsize=7)
    fig.tight_layout()
    return _save(fig, "Fig3_subject_scatter")


def fig4_ablation(c2):
    if len(c2) == 0:
        return []
    p = c2[(c2["Dataset"] == "Pooled") & (~c2["Is_Reference"].astype(bool))].copy()
    if len(p) == 0:
        return []
    cats = list(dict.fromkeys(p["Category"]))
    cat_col = {c: PALETTE[i] for i, c in enumerate(cats)}
    p = p.iloc[::-1].reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(9.5, 0.36 * len(p) + 1.6))
    for i, r in p.iterrows():
        c = cat_col[r["Category"]]
        ax.errorbar([r["Ref_Minus_Variant_FT_pp"]], [i], xerr=[[r["Ref_Minus_Variant_FT_pp"] - r["Ref_Minus_Variant_CI_Lo"]],
                    [r["Ref_Minus_Variant_CI_Hi"] - r["Ref_Minus_Variant_FT_pp"]]], fmt="o", color=c, ecolor=c, elinewidth=1.1, capsize=0, markersize=4.5)
    for c in cats:
        ax.plot([], [], "o", color=cat_col[c], label=c)
    ax.set_yticks(np.arange(len(p)))
    ax.set_yticklabels(p["Variant"])
    _zero(ax)
    n_ds, n_sub = int(p["N_Datasets"].max()), int(p["N_Subjects"].max())
    ax.set_xlabel("Reference minus variant, fine-tuned accuracy (pp); > 0 means the variant is worse")
    ds_txt = "1 dataset" if n_ds == 1 else f"{n_ds} datasets"
    ax.set_title(f"Baselines and component ablations, pooled over {ds_txt} (N={n_sub}); 95% CI resampling within dataset", loc="left", fontsize=9)
    _legend_below(ax, ncol=4)
    fig.tight_layout()
    return _save(fig, "Fig4_ablation")


def fig5_cross_dataset(e1, e3):
    if len(e1) == 0:
        return []
    from stages import E_LOGIT, E_NOGRL, E_PROBE_5F
    show = [(M_FBCSP, E_COLORS[M_FBCSP], "o"), (M_DANN, E_COLORS[M_DANN], "D"), (E_LOGIT, E_COLORS[E_LOGIT], "P"),
            (E_NOGRL, E_COLORS[E_NOGRL], "X"), (E_PROBE_5F, E_COLORS[E_PROBE_5F], "*")]
    pairs = list(dict.fromkeys(e1["Pair"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 0.55 * len(pairs) + 2.6), gridspec_kw={"width_ratios": [1.3, 1.0]})
    offs = np.linspace(-0.3, 0.3, len(show))
    for j, (m, c, mk) in enumerate(show):
        s = e1[e1["Model"] == m].set_index("Pair").reindex(pairs)
        ax1.plot(s["ZS_BAcc_Mean"], np.arange(len(pairs)) + offs[j], mk, color=c, markersize=5.5, linestyle="none", label=m)
    ax1.axvline(50.0, color=INK2, linewidth=0.9)
    rb = set(CONFIG["CROSS_DATASET"]["regime_b_pairs"])
    ax1.set_yticks(np.arange(len(pairs)))
    ax1.set_yticklabels([f"{p}{'  [B]' if p in rb else ''}" for p in pairs])
    ax1.invert_yaxis()
    ax1.set_xlabel("Zero-shot balanced accuracy on the target subjects (%)")
    ax1.set_title("A. Cross-dataset zero-shot accuracy ([B] = regime B pair)", loc="left")
    _legend_below(ax1, ncol=2, fontsize=7)
    if len(e3):
        mods = [M_FBCSP, M_TS, M_DANN, E_NOGRL, "Ensemble FBCSP+TS+DANN (fixed weights)"]
        for k, (regime, mfc) in enumerate((("A", True), ("B", False))):
            for i, m in enumerate(mods):
                r = e3[(e3["Regime"] == regime) & (e3["Model"] == m)]
                if len(r) == 0:
                    continue
                r = r.iloc[0]
                c = E_COLORS.get(m, PALETTE[i])
                y = i + (-0.15 if regime == "A" else 0.15)
                ax2.errorbar([r["Clustered_Delta_pp"]], [y], xerr=[[r["Clustered_Delta_pp"] - r["Clustered_CI_Lo"]], [r["Clustered_CI_Hi"] - r["Clustered_Delta_pp"]]],
                             fmt="o", color=c, ecolor=c, mfc=c if mfc else "white", mec=c, elinewidth=1.1, capsize=0, markersize=5)
        ax2.plot([], [], "o", color=INK2, label="regime A")
        ax2.plot([], [], "o", color=INK2, mfc="white", label="regime B")
        ax2.set_yticks(np.arange(len(mods)))
        ax2.set_yticklabels(mods)
        ax2.invert_yaxis()
        _zero(ax2)
        ax2.set_xlabel("Δ = fine-tuned − zero-shot (pp), unique target subjects, 95% CI")
        ax2.set_title("B. Calibration gain by transfer regime", loc="left")
        _legend_below(ax2, ncol=2)
    fig.tight_layout()
    return _save(fig, "Fig5_cross_dataset")


def fig6_variants(c3):
    if len(c3) == 0:
        return []
    variants = list(dict.fromkeys(c3["Variant"]))
    datasets = sorted(c3["Dataset"].unique())
    fig, ax = plt.subplots(figsize=(10.5, 0.62 * len(datasets) + 2.2))
    offs = np.linspace(-0.27, 0.27, len(variants))
    for j, v in enumerate(variants):
        s = c3[c3["Variant"] == v].set_index("Dataset").reindex(datasets)
        y = np.arange(len(datasets)) + offs[j]
        ax.errorbar(s["Variant_Minus_Ref_pp"], y, xerr=[s["Variant_Minus_Ref_pp"] - s["Variant_Minus_Ref_CI_Lo"], s["Variant_Minus_Ref_CI_Hi"] - s["Variant_Minus_Ref_pp"]],
                    fmt="os^D"[j % 4], color=PALETTE[j], ecolor=PALETTE[j], elinewidth=1.0, capsize=0, markersize=4.5,
                    label=f"{v} (vs {s['Reference_Model'].dropna().iloc[0] if s['Reference_Model'].notna().any() else ''})")
    ax.set_yticks(np.arange(len(datasets)))
    ax.set_yticklabels(datasets)
    ax.invert_yaxis()
    _zero(ax)
    ax.set_xlabel("Variant minus reference, fine-tuned accuracy (pp), 95% bootstrap CI")
    ax.set_title("Exploratory adaptation variants (same folds and splits as Stage B)", loc="left")
    _legend_below(ax, ncol=2, fontsize=7)
    fig.tight_layout()
    return _save(fig, "Fig6_exploratory_variants")


def fig7_preprocessing(e4):
    if len(e4) == 0:
        return []
    from stages import E_NOGRL
    targets = list(dict.fromkeys(e4["Target"]))
    conds = list(dict.fromkeys(e4["Condition"]))
    mods = [(M_FBCSP, E_COLORS[M_FBCSP], "o"), (M_DANN, E_COLORS[M_DANN], "D"), (E_NOGRL, E_COLORS[E_NOGRL], "X")]
    fig, axes = plt.subplots(1, len(targets), figsize=(6.8 * len(targets), 0.5 * len(conds) + 2.4), squeeze=False)
    for ax, tgt in zip(axes[0], targets):
        offs = np.linspace(-0.2, 0.2, len(mods))
        for j, (m, c, mk) in enumerate(mods):
            s = e4[(e4["Target"] == tgt) & (e4["Model"] == m)].set_index("Condition").reindex(conds)
            ax.plot(s["ZS_BAcc_Mean"], np.arange(len(conds)) + offs[j], mk, color=c, markersize=6, linestyle="none", label=m)
        ax.axvline(50.0, color=INK2, linewidth=0.9)
        ax.set_yticks(np.arange(len(conds)))
        ax.set_yticklabels(conds)
        ax.invert_yaxis()
        ax.set_xlabel("Zero-shot balanced accuracy (%)")
        ax.set_title(f"PhysionetMI (5 preprocessing conditions) -> {tgt}", loc="left")
        _legend_below(ax, ncol=3, fontsize=7)
    fig.tight_layout()
    return _save(fig, "Fig7_preprocessing_control")


def fig8_secondary(b5):
    if len(b5) == 0:
        return []
    g = b5[b5["Scenario"] == SCEN_CORE5]
    if len(g) == 0:
        return []
    panels = [("BAcc", "Δ balanced accuracy (pp)"), ("AUC", "Δ ROC-AUC (pp)"), ("Brier", "Δ Brier score x100 (negative = better)")]
    fig, axes = plt.subplots(1, 3, figsize=(14.0, 4.2), sharey=True)
    for ax, (metric, label) in zip(axes, panels):
        for i, m in enumerate(PRIMARY_MODELS):
            r = g[g["Model"] == m]
            if len(r) == 0:
                continue
            r = r.iloc[0]
            col, mk = MODEL_STYLE[m]
            ax.errorbar([r[f"{metric}_Delta"]], [i], xerr=[[r[f"{metric}_Delta"] - r[f"{metric}_CI_Lo"]], [r[f"{metric}_CI_Hi"] - r[f"{metric}_Delta"]]],
                        fmt=mk, color=col, ecolor=col, elinewidth=1.2, capsize=0, markersize=6)
        _zero(ax)
        ax.set_xlabel(label)
        ax.set_yticks(np.arange(len(PRIMARY_MODELS)))
        ax.set_yticklabels(PRIMARY_MODELS)
        ax.invert_yaxis()
    fig.suptitle(f"{SCEN_CORE5}: change from zero-shot to fine-tuned, random effects with HKSJ 95% CI (secondary metrics)",
                 x=0.01, ha="left", fontsize=10)
    fig.tight_layout()
    return _save(fig, "Fig8_secondary_metrics")


def fig9_repeated_cv(per):
    if len(per) == 0:
        return []
    ds_list = list(dict.fromkeys(per["Dataset"]))
    fig, axes = plt.subplots(1, len(ds_list), figsize=(5.2 * len(ds_list), 4.2), squeeze=False, sharey=False)
    for ax, ds in zip(axes[0], ds_list):
        sub = per[per["Dataset"] == ds]
        for i, m in enumerate(PRIMARY_MODELS):
            col, mk = MODEL_STYLE[m]
            gm = sub[sub["Model"] == m].sort_values("Replicate")
            if len(gm) == 0:
                continue
            b = gm[gm["Replicate"] == 0]
            if len(b):
                b = b.iloc[0]
                se = b["Delta_SD"] / np.sqrt(max(b["N_Subjects"], 1))
                ax.errorbar([i], [b["Delta_pp"]], yerr=[[1.96 * se], [1.96 * se]], fmt=mk, color=col, ecolor=col, elinewidth=1.0,
                            capsize=0, markersize=6)
            other = gm[gm["Replicate"] > 0]
            ax.plot(np.full(len(other), i + 0.18), other["Delta_pp"], mk, color=col, mfc="white", mec=col, markersize=5, linestyle="none")
        _zero(ax, vertical=False)
        ax.set_xticks(np.arange(len(PRIMARY_MODELS)))
        ax.set_xticklabels([m.replace("Ensemble ", "Ens. ") for m in PRIMARY_MODELS], rotation=25, ha="right")
        ax.set_ylabel("Dataset-mean Δ (pp)")
        ax.set_title(f"{ds} (n={int(sub['N_Subjects'].max())})", loc="left", fontsize=9)
    h1, = axes[0][0].plot([], [], "o", color=INK2, label="Stage B partition, ±1.96 × B-1 SE")
    h2, = axes[0][0].plot([], [], "o", color=INK2, mfc="white", label="new subject partition and seeds")
    fig.suptitle("C-1 repeated cross-validation: how much the dataset-level Δ moves with the subject partition and seeds",
                 x=0.01, ha="left", fontsize=10)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.legend(handles=[h1, h2], loc="lower center", ncol=2, frameon=False, fontsize=8, bbox_to_anchor=(0.5, 0.0))
    return _save(fig, "Fig9_repeated_cv")


def make_all_figures():
    _style()
    saved = []
    jobs = [
        ("Fig1", lambda: fig1_meta(_tbl("B_master_summary"), _tbl("B1_meta_analysis"))),
        ("Fig2", lambda: fig2_curve(_tbl("D1_calibration_curve"), _tbl("D2_paired_differences"))),
        ("Fig3", lambda: fig3_scatter(_tbl("B_subject_scores_all"), _tbl("B2_loss_audit"))),
        ("Fig4", lambda: fig4_ablation(_tbl("C2_ablation"))),
        ("Fig5", lambda: fig5_cross_dataset(_tbl("E1_pair_summary"), _tbl("E3_regime_summary"))),
        ("Fig6", lambda: fig6_variants(_tbl("C3_variants_by_dataset"))),
        ("Fig7", lambda: fig7_preprocessing(_tbl("E4_preprocessing_control"))),
        ("Fig8", lambda: fig8_secondary(_tbl("B5_secondary_metrics"))),
        ("Fig9", lambda: fig9_repeated_cv(_tbl("C1_repeated_cv_by_replicate"))),
    ]
    for name, job in jobs:
        try:
            saved.extend(job())
        except Exception as e:  # a figure must never stop the report
            print(f" [warn] {name} could not be drawn: {type(e).__name__}: {e}")
            plt.close("all")
    return saved


# =============================================================================================
# v4.2 confirmatory study
# =============================================================================================
def figG1_heldout(ds_sum, conf, comp):
    """Per held-out dataset: replicate-averaged mean Δ with 95% CI (±1.96 SE); the confirmatory estimate (mean of the
    dataset means, conditional 95% CI) and the v4.1 development estimate (Core-5, HKSJ CI) below. One panel per
    hypothesis, in the planned order."""
    if len(ds_sum) == 0 or len(conf) == 0 or "Model" not in conf.columns:
        return []
    order = list(conf.sort_values("Order")["Model"])
    datasets = list(dict.fromkeys(ds_sum["Dataset"]))
    n_rows = len(datasets) + 2
    fig, axes = plt.subplots(1, len(order), figsize=(3.2 * len(order) + 1.6, 0.42 * n_rows + 2.0), sharey=True, squeeze=False)
    sesoi = float(CONFIG["CONFIRMATORY"]["sesoi_pp"])
    for ax, model in zip(axes[0], order):
        col, mk = MODEL_STYLE.get(model, (PALETTE[0], "o"))
        ax.axvspan(-sesoi, sesoi, color=GRID, alpha=0.45, zorder=0, linewidth=0)
        sub = ds_sum[ds_sum["Model"] == model].set_index("Dataset").reindex(datasets)
        y = np.arange(len(datasets))
        lo = sub["Delta_Mean_pp"] - 1.96 * sub["Delta_SE"]
        hi = sub["Delta_Mean_pp"] + 1.96 * sub["Delta_SE"]
        ax.errorbar(sub["Delta_Mean_pp"], y, xerr=[sub["Delta_Mean_pp"] - lo, hi - sub["Delta_Mean_pp"]], fmt=mk, color=col,
                    ecolor=col, elinewidth=1.0, capsize=0, markersize=4.5)
        c = conf[conf["Model"] == model].iloc[0]
        yc = len(datasets) + 0.2
        ax.errorbar([c["Estimate_pp"]], [yc], xerr=[[c["Estimate_pp"] - c["CI95_Lo"]], [c["CI95_Hi"] - c["Estimate_pp"]]], fmt="D",
                    color=INK, ecolor=INK, elinewidth=1.6, capsize=0, markersize=6)
        r = comp[comp["Model"] == model] if len(comp) else comp
        if len(r) and "Dev_Core5_pp" in r.columns and pd.notna(r["Dev_Core5_pp"].iloc[0]):
            r = r.iloc[0]
            ax.errorbar([r["Dev_Core5_pp"]], [yc + 1.0], xerr=[[r["Dev_Core5_pp"] - r["Dev_Core5_CI_Lo"]], [r["Dev_Core5_CI_Hi"] - r["Dev_Core5_pp"]]],
                        fmt="s", color=INK2, mfc="white", ecolor=INK2, elinewidth=1.2, capsize=0, markersize=5.5)
        _zero(ax)
        ax.set_title(f"{c['Hypothesis']} {model}\n{c['Decision']} (one-sided p = {c['p_one_sided']:.5f})", loc="left", fontsize=8.5)
        ax.set_xlabel("Δ (pp)")
    n_by = ds_sum.groupby("Dataset")["N_Subjects"].first()
    labels = [f"{d} (n={int(n_by[d])})" for d in datasets] + ["Held-out: mean of datasets", "Development Core-5 (v4.1)"]
    axes[0][0].set_yticks(list(np.arange(len(datasets))) + [len(datasets) + 0.2, len(datasets) + 1.2])
    axes[0][0].set_yticklabels(labels)
    axes[0][0].invert_yaxis()
    fig.suptitle("v4.2 held-out datasets: calibration gain Δ = fine-tuned − zero-shot balanced accuracy, averaged over 3 "
                 f"cross-validation replicates (95% CIs; grey band = ±{sesoi:g} pp)", x=0.01, ha="left", fontsize=10)
    fig.tight_layout()
    return _save(fig, "FigG1_heldout_confirmatory")


def figG2_replicates(ds_sum):
    if len(ds_sum) == 0:
        return []
    datasets = list(dict.fromkeys(ds_sum["Dataset"]))
    rep_cols = sorted([c for c in ds_sum.columns if c.startswith("Delta_Rep") and c.endswith("_pp")])
    if not rep_cols:
        return []
    fig, axes = plt.subplots(1, len(datasets), figsize=(4.4 * len(datasets), 4.0), squeeze=False)
    for ax, ds in zip(axes[0], datasets):
        sub = ds_sum[ds_sum["Dataset"] == ds]
        for i, m in enumerate(PRIMARY_MODELS):
            r = sub[sub["Model"] == m]
            if len(r) == 0:
                continue
            r = r.iloc[0]
            col, mk = MODEL_STYLE[m]
            vals = [r[c] for c in rep_cols if pd.notna(r.get(c))]
            ax.plot(np.full(len(vals), i), vals, mk, color=col, mfc="white", mec=col, markersize=5, linestyle="none")
            ax.plot([i - 0.25, i + 0.25], [r["Delta_Mean_pp"]] * 2, color=col, linewidth=2.0)
        _zero(ax, vertical=False)
        ax.set_xticks(np.arange(len(PRIMARY_MODELS)))
        ax.set_xticklabels([m.replace("Ensemble ", "Ens. ") for m in PRIMARY_MODELS], rotation=25, ha="right")
        ax.set_ylabel("Dataset-mean Δ (pp)")
        ax.set_title(f"{ds} (n={int(sub['N_Subjects'].max())})", loc="left", fontsize=9)
    fig.suptitle("Held-out datasets: dataset-mean Δ in each cross-validation replicate (open symbols) and their mean (bar)",
                 x=0.01, ha="left", fontsize=10)
    fig.tight_layout()
    return _save(fig, "FigG2_heldout_replicates")


def make_confirmatory_figures():
    _style()
    saved = []
    jobs = [("FigG1", lambda: figG1_heldout(_tbl("G_dataset_summary"), _tbl("G_confirmatory_tests"), _tbl("G_development_comparison"))),
            ("FigG2", lambda: figG2_replicates(_tbl("G_dataset_summary")))]
    for name, job in jobs:
        try:
            saved.extend(job())
        except Exception as e:
            print(f" [warn] {name} could not be drawn: {type(e).__name__}: {e}")
            plt.close("all")
    return saved
