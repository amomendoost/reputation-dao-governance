"""
Combined comparison plots across all four DAOs.

Produces:
  - all_daos_comparison.png  (Figure 2 in EJIS submission)
  - all_daos_tau.png         (Figure 3 in EJIS submission)

Compares the actual token-weighted distribution with the counterfactual
reputation-weighted distribution at thirty-day snapshots throughout each
protocol's history.
"""

import os

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = os.path.dirname(os.path.abspath(__file__))

# Colour-blind safe, print-friendly palette
DAOS = {
    "compound": {"label": "Compound", "color": "#c0392b"},
    "uniswap":  {"label": "Uniswap",  "color": "#1f4e79"},
    "ens":      {"label": "ENS",      "color": "#2e7d32"},
    "aave":     {"label": "Aave",     "color": "#6a1b9a"},
}
TOKEN_COLOR = "#c0392b"
REP_COLOR = "#1f4e79"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.labelsize": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "legend.frameon": False,
    "legend.fontsize": 9,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
})


def plot_counterfactual_panel():
    fig, axes = plt.subplots(2, 4, figsize=(15, 7.5))
    for col, (dao, meta) in enumerate(DAOS.items()):
        df = pd.read_csv(os.path.join(OUT, f"counterfactual_{dao}.csv"))
        months = df["day"] / 30

        ax = axes[0, col]
        ax.plot(months, df["tok_gini"], color=TOKEN_COLOR, lw=1.6, label="Token (actual)")
        ax.plot(months, df["rep_gini"], color=REP_COLOR, lw=1.6, label="Reputation (counterfactual)")
        ax.set_title(f"{meta['label']}", fontweight="bold", loc="left", pad=6)
        ax.set_ylabel("Gini coefficient" if col == 0 else "")
        ax.set_ylim(0, 1)
        ax.grid(True, alpha=0.25, linestyle="--", linewidth=0.6)

        ax = axes[1, col]
        ax.plot(months, df["tok_top10"] * 100, color=TOKEN_COLOR, lw=1.6)
        ax.plot(months, df["rep_top10"] * 100, color=REP_COLOR, lw=1.6)
        ax.set_xlabel("Months since launch")
        ax.set_ylabel("Top-10 share (%)" if col == 0 else "")
        ax.grid(True, alpha=0.25, linestyle="--", linewidth=0.6)

    # One legend across the top
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.0),
               ncol=2, frameon=False, fontsize=10)

    plt.tight_layout(rect=[0, 0, 1, 0.95])
    out = os.path.join(OUT, "all_daos_comparison.png")
    plt.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    print(f"Saved: {out}")
    plt.close(fig)


def plot_tau_sensitivity():
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.4))
    metrics = [
        ("gini", "Gini coefficient"),
        ("nakamoto", "Nakamoto coefficient"),
        ("top10", "Top-10 share (%)"),
    ]
    for i, (metric, ylabel) in enumerate(metrics):
        for dao, meta in DAOS.items():
            df = pd.read_csv(os.path.join(OUT, f"tau_sensitivity_{dao}.csv"))
            last = df.sort_values("day").groupby("tau").last().reset_index()
            y = last[metric] * (100 if metric == "top10" else 1)
            axes[i].plot(last["tau"], y, "o-", color=meta["color"], lw=1.6,
                         markersize=6, label=meta["label"])
        axes[i].set_xlabel(r"$\tau$ (decay half-life, days)")
        axes[i].set_ylabel(ylabel)
        axes[i].set_title(f"({chr(97 + i)}) {ylabel}", fontweight="bold", loc="left", pad=6)
        axes[i].grid(True, alpha=0.25, linestyle="--", linewidth=0.6)
        if metric == "nakamoto":
            axes[i].set_yscale("log")

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.0),
               ncol=4, frameon=False, fontsize=10)

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    out = os.path.join(OUT, "all_daos_tau.png")
    plt.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    print(f"Saved: {out}")
    plt.close(fig)


def print_summary():
    print(f"\n{'=' * 90}\nFinal-snapshot summary (τ = 90 days)\n{'=' * 90}")
    print(f"{'DAO':<12} {'Voters':<10} {'TokGini':<10} {'RepGini':<10} "
          f"{'TokNak':<10} {'RepNak':<10} {'Tok-10%':<10} {'Rep-10%':<10}")
    for dao, meta in DAOS.items():
        df = pd.read_csv(os.path.join(OUT, f"counterfactual_{dao}.csv"))
        last = df.iloc[-1]
        print(f"{meta['label']:<12} {int(last['rep_n_active']):<10} "
              f"{last['tok_gini']:<10.3f} {last['rep_gini']:<10.3f} "
              f"{int(last['tok_nakamoto']):<10} {int(last['rep_nakamoto']):<10} "
              f"{last['tok_top10'] * 100:<10.1f} {last['rep_top10'] * 100:<10.1f}")


if __name__ == "__main__":
    plot_counterfactual_panel()
    plot_tau_sensitivity()
    print_summary()
