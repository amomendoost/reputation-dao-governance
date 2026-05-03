"""
Generate journal-quality plots from cadCAD simulation outputs.

Reads cadcad_*.csv produced by reputation_sim_cadcad.py.
Produces cadcad_core.png — the four-panel figure used as Figure 1
in the EJIS submission. Two scenarios are compared: token-weighted
voting (baseline) and reputation with exponential decay.

The futarchy extension is reserved for a follow-up paper and is
intentionally excluded here.
"""

import os
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = os.path.dirname(os.path.abspath(__file__))

# Two-scenario comparison; futarchy excluded for this paper.
SCENARIOS = ["token", "reputation"]
NAMES = {
    "token": "Token-weighted voting",
    "reputation": "Reputation with exponential decay",
}
# Muted, print-friendly journal palette (red/blue, colour-blind safe)
COLORS = {"token": "#c0392b", "reputation": "#1f4e79"}
LINESTYLES = {"token": "-", "reputation": "-"}

# Journal-style typography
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


def load_data():
    data = {}
    for sc in SCENARIOS:
        df = pd.read_csv(os.path.join(OUT, f"cadcad_{sc}.csv"))
        df = df[df["timestep"] > 0].reset_index(drop=True)
        data[sc] = df
    return data


def aggregate(df, metric):
    """Return mean and inter-quartile band (25%-75%) over runs.

    A 95% CI band is too wide for metrics whose between-run variance is
    driven by random initial allocations (notably attacker share under
    token voting), which over-shades the panel and obscures the mean
    trajectory. Reporting the IQR keeps the band tight while still
    communicating run-to-run variation honestly.
    """
    grouped = df.groupby("timestep")[metric]
    return {
        "days": sorted(grouped.groups.keys()),
        "mean": grouped.mean().sort_index().values,
        "lo": grouped.quantile(0.25).sort_index().values,
        "hi": grouped.quantile(0.75).sort_index().values,
    }


def plot_core(data):
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.5))
    panels = [
        ("gini", "(a) Gini coefficient", "Gini  (0 = equal, 1 = concentrated)", axes[0, 0]),
        ("nakamoto", "(b) Nakamoto coefficient", "Number of voters jointly holding > 50%", axes[0, 1]),
        ("participation", "(c) Participation rate", "Active share of population", axes[1, 0]),
        ("attack_pwr", "(d) Attacker share of voting power", "Fraction held by attacker agents", axes[1, 1]),
    ]
    for metric, panel_title, ylabel, ax in panels:
        for sc in SCENARIOS:
            agg = aggregate(data[sc], metric)
            days = agg["days"]
            ax.plot(days, agg["mean"], label=NAMES[sc], color=COLORS[sc],
                    linewidth=1.8, linestyle=LINESTYLES[sc])
            ax.fill_between(days, agg["lo"], agg["hi"], alpha=0.18, color=COLORS[sc],
                            linewidth=0)
        ax.set_title(panel_title, loc="left", fontweight="bold", pad=8)
        ax.set_xlabel("Day")
        ax.set_ylabel(ylabel)
        ax.grid(True, alpha=0.25, linestyle="--", linewidth=0.6)
        if metric == "participation":
            ax.set_ylim(0, 1.05)
        elif metric == "gini":
            ax.set_ylim(0, 1.0)
        elif metric == "attack_pwr":
            ax.set_ylim(0, max(0.12, ax.get_ylim()[1]))

    # One legend for the whole figure (top-centre)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    for ax in axes.flat:
        if ax.get_legend() is not None:
            ax.get_legend().remove()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.0),
               ncol=2, frameon=False, fontsize=10)

    plt.tight_layout(rect=[0, 0, 1, 0.96])
    out = os.path.join(OUT, "cadcad_core.png")
    plt.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    print(f"Saved: {out}")


def print_final_values(data):
    print(f"\n{'='*60}\nFinal-day means\n{'='*60}")
    for sc in SCENARIOS:
        last = data[sc][data[sc]["timestep"] == data[sc]["timestep"].max()]
        print(f"  {NAMES[sc]:<40} Gini={last['gini'].mean():.3f}  "
              f"Nak={last['nakamoto'].mean():.0f}  "
              f"Atk={last['attack_pwr'].mean():.4f}")


if __name__ == "__main__":
    data = load_data()
    plot_core(data)
    # Remove the legacy futarchy plot if it exists
    legacy_quality = os.path.join(OUT, "cadcad_quality.png")
    if os.path.exists(legacy_quality):
        os.remove(legacy_quality)
        print(f"Removed legacy plot: {legacy_quality}")
    print_final_values(data)
