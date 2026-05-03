"""
Strategic-farming stress test for the counterfactual.

Bounds the Goodhart's-law concern by simulating a farming response: the
top-5% most-active addresses (those most likely to game a reputation rule)
have their reputation contributions boosted by 1.5x and 2.0x. We compare
the resulting reputation-weighted Gini against the baseline counterfactual
to test whether the qualitative cross-DAO ordering is preserved.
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


def compute_rep_with_top_boost(votes_df, props_df, top_pct=0.05, top_multiplier=1.0):
    """Compute final-snapshot reputation, with the top fraction of most-active
    voters' contributions multiplied by top_multiplier.
    """
    counts = votes_df.groupby("voter").size().sort_values(ascending=False)
    n_top = max(1, int(len(counts) * top_pct))
    top_addrs = set(counts.index[:n_top].str.lower())

    events = []
    for _, r in votes_df.iterrows():
        addr = r["voter"].lower()
        gain = W_VOTE * (top_multiplier if addr in top_addrs else 1.0)
        events.append((r["block"], addr, gain))
    for _, r in props_df.iterrows():
        addr = r["proposer"].lower()
        gain = W_PROPOSE * (top_multiplier if addr in top_addrs else 1.0)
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
    print("Strategic-farming stress test (top-5% activity boost)")
    print("=" * 70)

    rows = []
    for dao in ["compound", "uniswap", "ens", "aave"]:
        votes = pd.read_csv(os.path.join(OUT, f"{dao}_votes.csv"),
                           dtype={"votes": "object"})
        votes = votes.sort_values("block").reset_index(drop=True)
        props_path = os.path.join(OUT, f"{dao}_proposals.csv")
        props = pd.read_csv(props_path) if os.path.exists(props_path) else \
                pd.DataFrame(columns=["block", "proposer"])

        results = {}
        for label, mult in [("baseline", 1.0), ("farming_1.5x", 1.5), ("farming_2.0x", 2.0)]:
            rep_vals = compute_rep_with_top_boost(votes, props, top_pct=0.05, top_multiplier=mult)
            if rep_vals is None:
                continue
            results[label] = gini(rep_vals)

        baseline = results["baseline"]
        farm15 = results["farming_1.5x"]
        farm20 = results["farming_2.0x"]

        rows.append({
            "dao": dao,
            "baseline_gini": baseline,
            "farming_1.5x_gini": farm15,
            "farming_2.0x_gini": farm20,
            "delta_1.5x": farm15 - baseline,
            "delta_2.0x": farm20 - baseline,
        })

        print(f"\n{dao}:")
        print(f"  Baseline Gini:        {baseline:.4f}")
        print(f"  Farming top-5% x1.5:  {farm15:.4f}  (delta: {farm15-baseline:+.4f})")
        print(f"  Farming top-5% x2.0:  {farm20:.4f}  (delta: {farm20-baseline:+.4f})")

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "farming_analysis_results.csv"), index=False)
    print(f"\nSaved: farming_analysis_results.csv")

    print("\n=== Cross-DAO ordering check ===")
    for col in ["baseline_gini", "farming_1.5x_gini", "farming_2.0x_gini"]:
        ordered = df.sort_values(col)["dao"].tolist()
        print(f"  {col}: {ordered}")


if __name__ == "__main__":
    main()
