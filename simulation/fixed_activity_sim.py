"""
Fixed-activity simulation: same activity rates in token and reputation scenarios.
Verifies the claim that even without activity asymmetry, reputation produces
substantial redistribution.
"""

import os
import time

import numpy as np
import pandas as pd

OUT = os.path.dirname(os.path.abspath(__file__))

N = 1000
T = 365
N_MC = 50
TAU = 90
W_VOTE, W_REVIEW, W_PROPOSE = 1, 3, 5

# FIXED activity rates: SAME for both scenarios.
# Honest 50%, self-interested 20%, attacker time-dependent (75% then 15%).
RATE_HONEST = 0.50
RATE_SELFISH = 0.20
RATE_ATTACK_EARLY = 0.75
RATE_ATTACK_LATE = 0.15


def gini(w):
    s = np.sort(np.asarray(w, dtype=float))
    n = len(s)
    if s.sum() == 0:
        return 0.0
    return float((2 * np.sum(np.arange(1, n + 1) * s) / (n * s.sum())) - (n + 1) / n)


def nakamoto(w):
    s = np.sort(np.asarray(w, dtype=float))[::-1]
    if s.sum() == 0:
        return len(w)
    return int(min(np.searchsorted(np.cumsum(s), 0.5 * s.sum()) + 1, len(w)))


def herfindahl(w):
    s = np.asarray(w, dtype=float)
    total = s.sum()
    if total == 0:
        return 0.0
    p = s / total
    return float(np.sum(p ** 2))


def init_token_distribution(n):
    t = np.zeros(n)
    t[:8] = np.random.dirichlet(np.ones(8) * 5) * 0.50
    t[8:28] = np.random.exponential(0.01, 20)
    t[8:28] = t[8:28] / t[8:28].sum() * 0.20
    t[28:100] = np.random.exponential(0.002, 72)
    t[28:100] = t[28:100] / t[28:100].sum() * 0.15
    t[100:] = np.random.exponential(0.00001, n - 100)
    t[100:] = t[100:] / t[100:].sum() * 0.15
    np.random.shuffle(t)
    return t


def init_agents(n):
    types = np.array(["honest"] * 700 + ["selfish"] * 200 + ["attacker"] * 100)
    np.random.shuffle(types)
    return types


def daily_activity_prob(tp, t):
    """FIXED — same in both scenarios."""
    if tp == "honest":
        return RATE_HONEST
    if tp == "selfish":
        return RATE_SELFISH
    return RATE_ATTACK_EARLY if t < 90 else RATE_ATTACK_LATE


def run_one(scenario, seed):
    np.random.seed(seed)
    types = init_agents(N)
    tokens = init_token_distribution(N)
    rep = np.zeros(N)
    decay = 2 ** (-1.0 / TAU)

    for t in range(T):
        active = np.zeros(N, dtype=bool)
        dr = np.zeros(N)
        for i in range(N):
            if np.random.random() < daily_activity_prob(types[i], t):
                active[i] = True
                if types[i] in ("honest", "attacker"):
                    dr[i] = (
                        W_VOTE * np.random.poisson(1.5)
                        + W_PROPOSE * (1 if np.random.random() < 0.05 else 0)
                        + W_REVIEW * (1 if np.random.random() < 0.15 else 0)
                    )
                else:
                    dr[i] = W_VOTE * np.random.poisson(1.0)
        if scenario == "reputation":
            rep = rep * decay + dr

    if scenario == "token":
        weights = tokens
    else:
        total = rep.sum()
        weights = rep / total if total > 0 else np.ones(N) / N

    return {
        "gini": gini(weights),
        "nakamoto": nakamoto(weights),
        "herfindahl": herfindahl(weights),
        "attack_share": float(weights[types == "attacker"].sum()),
    }


def main():
    print(f"Running {N_MC} MC runs of fixed-activity simulation per scenario...")
    results = {"token": [], "reputation": []}
    for sc in ("token", "reputation"):
        print(f"\nScenario: {sc}")
        t0 = time.time()
        for run in range(N_MC):
            seed = run * 17 + 31 + (0 if sc == "token" else 1)
            results[sc].append(run_one(sc, seed))
        print(f"  Done in {time.time() - t0:.0f}s")

    print("\n=== Fixed-activity simulation results (final day, mean across 50 MC) ===")
    for sc, rows in results.items():
        df = pd.DataFrame(rows)
        print(f"\n{sc}:")
        for col in ["gini", "nakamoto", "herfindahl", "attack_share"]:
            print(f"  {col:14s} = {df[col].mean():.4f}  (std {df[col].std():.4f})")

    # Save
    out_csv = os.path.join(OUT, "fixed_activity_results.csv")
    rows = []
    for sc, rs in results.items():
        for run, r in enumerate(rs):
            rows.append({"scenario": sc, "run": run, **r})
    pd.DataFrame(rows).to_csv(out_csv, index=False)
    print(f"\nSaved: {out_csv}")


if __name__ == "__main__":
    main()
