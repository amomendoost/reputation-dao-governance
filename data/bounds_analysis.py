"""
Behavioural-equivalence bounds analysis for the counterfactual.

Two scenarios:
1. Engagement (×1.5): bottom 50% of voters re-weighted as if engaging at 1.5×
   their observed rate (i.e., reputation gain inflated for casual voters).
2. Disengagement (×0.5): bottom 50% re-weighted at 0.5× observed.

For each, we recompute the reputation-weighted Gini and compare against the
baseline counterfactual.
"""

import os

import numpy as np
import pandas as pd

OUT = os.path.dirname(os.path.abspath(__file__))
SECS_PER_BLOCK = 12.0
W_VOTE = 1
W_PROPOSE = 5
TAU = 90
DECAY_PER_DAY = 2 ** (-1.0 / TAU)


def gini(values):
    a = np.sort(np.array(values, dtype=float))
    n = len(a)
    if n == 0 or a.sum() == 0:
        return 0.0
    return (2 * np.sum(np.arange(1, n + 1) * a) / (n * a.sum())) - (n + 1) / n


def compute_rep_with_multiplier(votes_df, props_df, casual_multiplier=1.0):
    """Compute final-snapshot reputation, with bottom-50% voters' contributions
    multiplied by casual_multiplier.
    """
    counts = votes_df.groupby("voter").size()
    median_act = counts.median()
    casual_voters = set(counts[counts <= median_act].index.str.lower())

    events = []
    for _, r in votes_df.iterrows():
        addr = r["voter"].lower()
        gain = W_VOTE * (casual_multiplier if addr in casual_voters else 1.0)
        events.append((r["block"], addr, gain))
    for _, r in props_df.iterrows():
        addr = r["proposer"].lower()
        gain = W_PROPOSE * (casual_multiplier if addr in casual_voters else 1.0)
        events.append((r["block"], addr, gain))
    events.sort(key=lambda x: x[0])

    if not events:
        return None

    ref_block = events[0][0]
    rep = {}
    last_day = 0.0
    for block, addr, gain in events:
        day = (block - ref_block) * SECS_PER_BLOCK / 86400.0
        dt = day - last_day
        if dt > 0:
            d = DECAY_PER_DAY ** dt
            for a in list(rep.keys()):
                rep[a] *= d
        last_day = day
        rep[addr] = rep.get(addr, 0) + gain

    return list(rep.values())


def main():
    print("Behavioural-equivalence bounds analysis")
    print("=" * 70)

    rows = []
    for dao in ["compound", "uniswap", "ens", "aave"]:
        votes = pd.read_csv(os.path.join(OUT, f"{dao}_votes.csv"),
                           dtype={"votes": "object"})
        votes = votes.sort_values("block").reset_index(drop=True)
        props_path = os.path.join(OUT, f"{dao}_proposals.csv")
        props = pd.read_csv(props_path) if os.path.exists(props_path) else \
                pd.DataFrame(columns=["block", "proposer"])

        # Three scenarios
        results = {}
        for label, mult in [("baseline", 1.0), ("disengagement_0.5x", 0.5), ("engagement_1.5x", 1.5)]:
            rep_vals = compute_rep_with_multiplier(votes, props, casual_multiplier=mult)
            if rep_vals is None:
                continue
            results[label] = gini(rep_vals)

        baseline = results["baseline"]
        disen = results["disengagement_0.5x"]
        engag = results["engagement_1.5x"]

        rows.append({
            "dao": dao,
            "baseline_gini": baseline,
            "disengagement_gini": disen,
            "engagement_gini": engag,
            "delta_disen": disen - baseline,
            "delta_engag": engag - baseline,
        })

        print(f"\n{dao}:")
        print(f"  Baseline Gini:       {baseline:.4f}")
        print(f"  Disengagement (×0.5): {disen:.4f}  (delta: {disen-baseline:+.4f})")
        print(f"  Engagement (×1.5):    {engag:.4f}  (delta: {engag-baseline:+.4f})")

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "bounds_analysis_results.csv"), index=False)
    print(f"\nSaved: bounds_analysis_results.csv")
    print("\n=== Summary table for paper ===")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
