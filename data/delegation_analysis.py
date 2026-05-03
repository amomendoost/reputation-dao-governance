"""
Distinguish participation concentration from delegation concentration.

Participation concentration (PC): how concentrated is the vote-event count
across active addresses. Captured by the Gini of per-voter vote counts.

Delegation concentration (DC): how concentrated is the delegated voting
weight across active addresses. Captured by the Gini of per-voter
maximum vote weight (a proxy for the peak delegated power that
accumulates with each address; the actual delegated balance is a
function of token holdings + DelegateChanged events on the COMP/UNI/
ENS/AAVE token contracts, but the on-chain VoteCast logs already carry
the realised delegated weight at the moment of each vote).

For each DAO we report:
  - PC (Gini of vote counts)
  - DC (Gini of max-weight per voter)
  - Pearson correlation between voter activity and voter weight
  - Top-30 share of votes (participation) and top-30 share of weight
    (delegation)

The two concentrations are conceptually distinct:
  - High PC, low DC: many delegates cast votes, weights spread.
  - Low PC, high DC: few addresses hold most weight; delegated voting
    power sits with a small set even if many addresses are active.
  - High PC, high DC: the delegate cohort is small and concentrated
    (Compound).
  - Low PC, low DC: broad active electorate with diffuse weight
    (Uniswap).
"""

import os
import numpy as np
import pandas as pd

OUT = os.path.dirname(os.path.abspath(__file__))


def gini(values):
    a = np.sort(np.asarray(values, dtype=float))
    n = len(a)
    if n == 0 or a.sum() == 0:
        return 0.0
    return float((2 * np.sum(np.arange(1, n + 1) * a) / (n * a.sum()))
                 - (n + 1) / n)


def top_k_share(values, k):
    s = np.sort(np.asarray(values, dtype=float))[::-1]
    if s.sum() == 0:
        return 0.0
    return float(s[:k].sum() / s.sum())


def analyse(dao):
    path = os.path.join(OUT, f"{dao}_votes.csv")
    df = pd.read_csv(path, dtype={"votes": "object"})
    df["votes"] = df["votes"].astype(float)

    # Per-voter aggregates
    by_voter = df.groupby("voter").agg(
        count=("votes", "size"),
        max_weight=("votes", "max"),
        sum_weight=("votes", "sum"),
        mean_weight=("votes", "mean"),
    ).reset_index()

    counts = by_voter["count"].values
    max_w = by_voter["max_weight"].values

    # Participation concentration
    pc_gini = gini(counts)
    pc_top30 = top_k_share(counts, 30)

    # Delegation concentration (max-weight per voter)
    dc_gini = gini(max_w)
    dc_top30 = top_k_share(max_w, 30)

    # Correlation between activity and weight
    if len(counts) > 1 and counts.std() > 0 and max_w.std() > 0:
        r = float(np.corrcoef(counts, max_w)[0, 1])
    else:
        r = float("nan")

    # Are the top participants also the top weight holders?
    top30_by_count = by_voter.nlargest(30, "count")["voter"].values
    top30_by_weight = by_voter.nlargest(30, "max_weight")["voter"].values
    overlap = len(set(top30_by_count) & set(top30_by_weight))

    return {
        "dao": dao,
        "n_voters": len(by_voter),
        "n_votes": int(counts.sum()),
        "PC_gini": pc_gini,
        "PC_top30": pc_top30,
        "DC_gini": dc_gini,
        "DC_top30": dc_top30,
        "corr_count_weight": r,
        "top30_overlap": overlap,
    }


def main():
    rows = []
    for dao in ["compound", "uniswap", "ens", "aave"]:
        rows.append(analyse(dao))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "delegation_analysis.csv"), index=False)

    print("=" * 95)
    print(f"{'DAO':<10}  {'voters':>7}  {'votes':>7}   "
          f"{'PC_gini':>8} {'PC_top30':>9}    "
          f"{'DC_gini':>8} {'DC_top30':>9}    "
          f"{'r(c,w)':>7}  {'overlap':>7}")
    print("=" * 95)
    for r in rows:
        print(f"{r['dao']:<10}  {r['n_voters']:>7}  {r['n_votes']:>7}   "
              f"{r['PC_gini']:>8.3f} {r['PC_top30']:>9.3f}    "
              f"{r['DC_gini']:>8.3f} {r['DC_top30']:>9.3f}    "
              f"{r['corr_count_weight']:>7.3f}  {r['top30_overlap']:>7}/30")

    print()
    print("Interpretation:")
    print("  PC_gini: Gini of per-voter vote counts (participation concentration)")
    print("  DC_gini: Gini of per-voter max delegated voting weight")
    print("  r(c,w):  correlation between voter activity and voter weight")
    print("  overlap: # of voters in BOTH the top-30 by count and top-30 by weight")
    print()
    print("If a DAO has both PC and DC high AND high overlap, the highly active")
    print("addresses are also the highly delegated ones — the canonical")
    print("'professional delegate' pattern.")


if __name__ == "__main__":
    main()
