"""
Counterfactual Analysis: Apply our reputation mechanism to real Compound data.

Question: If Compound had used the reputation mechanism instead of token voting,
how would the power distribution differ?

Methodology:
1. Read real on-chain governance events (VoteCast, ProposalCreated)
2. For each event, accrue reputation per our model (formula 3-1)
3. Apply exponential decay (formula 3-2) over time
4. Compute weights and metrics under reputation (formula 3-4, 3-7, 3-8)
5. Compare against the actual token-based distribution
"""
import os
import csv
import time
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = os.path.dirname(os.path.abspath(__file__))

# Reputation parameters (matching Chapter 3)
TAU = 90              # half-life in days
W_VOTE = 1
W_PROPOSE = 5
DECAY_PER_DAY = 2 ** (-1.0 / TAU)

# Approximate seconds per Ethereum block (post-merge ≈ 12s)
SECS_PER_BLOCK = 12.0
GENESIS_TS = 1438269988  # Ethereum block 0 timestamp


def block_to_day(block, ref_block, ref_day=0):
    """Convert block number to days since reference block."""
    return ref_day + (block - ref_block) * SECS_PER_BLOCK / 86400.0


def build_reputation_history(votes_df, props_df, snapshot_days):
    """
    For each snapshot day, compute reputation R_i and decision weight w_i for every active address.
    Returns: dict[day] -> dict[address] -> rep
    """
    # Combine events into single timeline
    events = []
    for _, r in votes_df.iterrows():
        events.append((r['block'], r['voter'].lower(), W_VOTE))
    for _, r in props_df.iterrows():
        events.append((r['block'], r['proposer'].lower(), W_PROPOSE))
    events.sort(key=lambda x: x[0])

    if not events:
        return {}

    # Reference block = first event
    ref_block = events[0][0]

    # Convert to (day, addr, gain)
    events_day = [(block_to_day(b, ref_block), a, g) for b, a, g in events]
    max_day = events_day[-1][0]

    # Process events in order, snapshot rep at each requested day
    rep = {}
    last_decay_day = 0.0
    snapshots = {}
    snap_idx = 0
    sorted_snaps = sorted(snapshot_days)

    for ev_day, addr, gain in events_day:
        # Take any snapshots that fall before this event
        while snap_idx < len(sorted_snaps) and sorted_snaps[snap_idx] <= ev_day:
            snap_day = sorted_snaps[snap_idx]
            # Decay all rep to snap_day
            dt = snap_day - last_decay_day
            decay = DECAY_PER_DAY ** dt if dt > 0 else 1.0
            snap = {a: r * decay for a, r in rep.items() if r * decay > 1e-9}
            snapshots[snap_day] = snap
            snap_idx += 1

        # Decay rep up to current event time
        dt = ev_day - last_decay_day
        if dt > 0:
            decay = DECAY_PER_DAY ** dt
            for a in list(rep.keys()):
                rep[a] *= decay
        last_decay_day = ev_day

        # Add new gain
        rep[addr] = rep.get(addr, 0) + gain

    # Final snapshots
    while snap_idx < len(sorted_snaps):
        snap_day = sorted_snaps[snap_idx]
        dt = snap_day - last_decay_day
        decay = DECAY_PER_DAY ** dt if dt > 0 else 1.0
        snap = {a: r * decay for a, r in rep.items() if r * decay > 1e-9}
        snapshots[snap_day] = snap
        snap_idx += 1

    return snapshots, max_day, ref_block


def gini(values):
    a = np.sort(np.array(values, dtype=float))
    n = len(a)
    if n == 0 or a.sum() == 0:
        return 0.0
    return (2 * np.sum(np.arange(1, n + 1) * a) / (n * a.sum())) - (n + 1) / n


def nakamoto(values):
    a = np.sort(np.array(values, dtype=float))[::-1]
    if len(a) == 0 or a.sum() == 0:
        return 0
    return int(np.searchsorted(np.cumsum(a), 0.5 * a.sum()) + 1)


def shannon_entropy(values):
    s = np.asarray(values, dtype=float)
    total = s.sum()
    if total == 0:
        return 0.0
    p = s[s > 0] / total
    return float(-np.sum(p * np.log2(p)))


def normalized_entropy(values):
    s = np.asarray(values, dtype=float)
    n_active = int((s > 0).sum())
    if n_active <= 1:
        return 0.0
    H = shannon_entropy(s)
    return float(H / np.log2(n_active))


def herfindahl(values):
    s = np.asarray(values, dtype=float)
    total = s.sum()
    if total == 0:
        return 0.0
    p = s / total
    return float(np.sum(p ** 2))


def metrics_from_rep(snap):
    if not snap:
        return {"gini": np.nan, "nakamoto": 0, "entropy_norm": np.nan, "herfindahl": np.nan,
                "n_active": 0, "top1": np.nan, "top10": np.nan}
    vals = np.array(list(snap.values()))
    s = vals.sum()
    if s == 0:
        return {"gini": np.nan, "nakamoto": 0, "entropy_norm": np.nan, "herfindahl": np.nan,
                "n_active": len(vals), "top1": np.nan, "top10": np.nan}
    sorted_vals = np.sort(vals)[::-1]
    return {
        "gini": gini(vals),
        "nakamoto": nakamoto(vals),
        "entropy_norm": normalized_entropy(vals),
        "herfindahl": herfindahl(vals),
        "n_active": len(vals),
        "top1": sorted_vals[0] / s,
        "top10": sorted_vals[:10].sum() / s if len(sorted_vals) >= 10 else 1.0,
    }


def metrics_from_token_votes(votes_df_at_time):
    """Compute metrics from real vote weights as a snapshot of plutocracy."""
    if len(votes_df_at_time) == 0:
        return {"gini": np.nan, "nakamoto": 0, "entropy_norm": np.nan, "herfindahl": np.nan,
                "n_active": 0, "top1": np.nan, "top10": np.nan}
    by_voter = votes_df_at_time.groupby("voter")["votes"].max().values / 1e18
    return {
        "gini": gini(by_voter),
        "nakamoto": nakamoto(by_voter),
        "entropy_norm": normalized_entropy(by_voter),
        "herfindahl": herfindahl(by_voter),
        "n_active": len(by_voter),
        "top1": by_voter.max() / by_voter.sum() if by_voter.sum() > 0 else 0,
        "top10": np.sort(by_voter)[::-1][:10].sum() / by_voter.sum() if by_voter.sum() > 0 else 0,
    }


def main(protocol="compound"):
    """protocol: 'compound' or 'uniswap'"""
    # Load data
    votes_path = os.path.join(OUT, f"{protocol}_votes.csv")
    props_path = os.path.join(OUT, f"{protocol}_proposals.csv")
    if not os.path.exists(votes_path):
        print(f"ERROR: {votes_path} not found. Run fetch_{protocol}.py first.")
        return
    print(f"Loading {votes_path} ...")
    # votes column contains huge wei amounts that overflow int64 — read as object then convert via float
    votes = pd.read_csv(votes_path, dtype={"votes": "object"})
    votes["votes"] = votes["votes"].astype(float)
    print(f"  {len(votes)} vote events")
    if os.path.exists(props_path):
        print(f"Loading {props_path} ...")
        props = pd.read_csv(props_path)
        print(f"  {len(props)} proposals")
    else:
        print(f"  No proposals file; using votes only")
        props = pd.DataFrame(columns=["block", "tx", "proposal_id", "proposer"])

    # Sort by block
    votes = votes.sort_values("block").reset_index(drop=True)
    props = props.sort_values("block").reset_index(drop=True)

    # Define snapshot timeline: every 30 days from start to end
    first_block = votes["block"].iloc[0]
    last_block = votes["block"].iloc[-1]
    total_days = (last_block - first_block) * SECS_PER_BLOCK / 86400.0
    print(f"\nTimespan: ~{total_days:.0f} days ({total_days/365:.1f} years)")

    snapshot_days = list(range(30, int(total_days) + 30, 30))
    print(f"Snapshots: {len(snapshot_days)} (every 30 days)")

    print("\nBuilding counterfactual reputation history...")
    snaps, max_day, ref_block = build_reputation_history(votes, props, snapshot_days)
    print(f"  built {len(snaps)} snapshots")

    # Compute metrics at each snapshot
    rows = []
    for day in sorted(snaps.keys()):
        m_rep = metrics_from_rep(snaps[day])
        # Real token-based snapshot: use all votes up to this day
        block_at_day = ref_block + day * 86400 / SECS_PER_BLOCK
        votes_so_far = votes[votes["block"] <= block_at_day]
        m_tok = metrics_from_token_votes(votes_so_far)
        rows.append({
            "day": day,
            "rep_gini": m_rep["gini"],
            "rep_nakamoto": m_rep["nakamoto"],
            "rep_entropy_norm": m_rep["entropy_norm"],
            "rep_herfindahl": m_rep["herfindahl"],
            "rep_n_active": m_rep["n_active"],
            "rep_top1": m_rep["top1"],
            "rep_top10": m_rep["top10"],
            "tok_gini": m_tok["gini"],
            "tok_nakamoto": m_tok["nakamoto"],
            "tok_entropy_norm": m_tok["entropy_norm"],
            "tok_herfindahl": m_tok["herfindahl"],
            "tok_n_active": m_tok["n_active"],
            "tok_top1": m_tok["top1"],
            "tok_top10": m_tok["top10"],
        })

    df = pd.DataFrame(rows)
    out_csv = os.path.join(OUT, f"counterfactual_{protocol}.csv")
    df.to_csv(out_csv, index=False)
    print(f"\nSaved results: {out_csv}")

    # Print final comparison
    final = df.iloc[-1]
    print(f"\n{'='*60}")
    print(f"FINAL COMPARISON (day {int(final['day'])})")
    print(f"{'='*60}")
    print(f"  Gini       : Token={final['tok_gini']:.3f}  | Reputation={final['rep_gini']:.3f}")
    print(f"  Nakamoto   : Token={int(final['tok_nakamoto'])}      | Reputation={int(final['rep_nakamoto'])}")
    print(f"  Entropy*   : Token={final['tok_entropy_norm']:.3f}  | Reputation={final['rep_entropy_norm']:.3f}")
    print(f"  Herfindahl : Token={final['tok_herfindahl']:.4f}  | Reputation={final['rep_herfindahl']:.4f}")
    print(f"  Top-1      : Token={final['tok_top1']:.3f}  | Reputation={final['rep_top1']:.3f}")
    print(f"  Top-10     : Token={final['tok_top10']:.3f}  | Reputation={final['rep_top10']:.3f}")
    print(f"  Active     : Token={int(final['tok_n_active'])}     | Reputation={int(final['rep_n_active'])}")
    print(f"  *Entropy normalized: 0=concentrated, 1=uniform")

    # Plot
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    months = df["day"] / 30.0

    ax = axes[0, 0]
    ax.plot(months, df["tok_gini"], label="Token (real)", color="#e74c3c", lw=2)
    ax.plot(months, df["rep_gini"], label="Reputation (counterfactual)", color="#3498db", lw=2)
    ax.set_xlabel("Months since first vote"); ax.set_ylabel("Gini coefficient")
    ax.set_title("Gini: Token vs Reputation (Compound)", fontweight="bold")
    ax.legend(); ax.grid(True, alpha=0.3); ax.set_ylim(0, 1)

    ax = axes[0, 1]
    ax.plot(months, df["tok_nakamoto"], label="Token (real)", color="#e74c3c", lw=2)
    ax.plot(months, df["rep_nakamoto"], label="Reputation (counterfactual)", color="#3498db", lw=2)
    ax.set_xlabel("Months since first vote"); ax.set_ylabel("Nakamoto coefficient")
    ax.set_title("Nakamoto: Token vs Reputation", fontweight="bold")
    ax.legend(); ax.grid(True, alpha=0.3); ax.set_yscale("log")

    ax = axes[1, 0]
    ax.plot(months, df["tok_top1"]*100, label="Token (real)", color="#e74c3c", lw=2)
    ax.plot(months, df["rep_top1"]*100, label="Reputation (counterfactual)", color="#3498db", lw=2)
    ax.set_xlabel("Months"); ax.set_ylabel("Top-1 power share (%)")
    ax.set_title("Top-1 holder power", fontweight="bold")
    ax.legend(); ax.grid(True, alpha=0.3)

    ax = axes[1, 1]
    ax.plot(months, df["tok_top10"]*100, label="Token (real)", color="#e74c3c", lw=2)
    ax.plot(months, df["rep_top10"]*100, label="Reputation (counterfactual)", color="#3498db", lw=2)
    ax.set_xlabel("Months"); ax.set_ylabel("Top-10 power share (%)")
    ax.set_title("Top-10 cumulative power", fontweight="bold")
    ax.legend(); ax.grid(True, alpha=0.3)

    plt.suptitle(f"{protocol.capitalize()} DAO: Token vs Reputation (Counterfactual)", fontsize=14, fontweight="bold")
    plt.tight_layout()
    plot_path = os.path.join(OUT, f"counterfactual_{protocol}.png")
    plt.savefig(plot_path, dpi=200, bbox_inches="tight")
    print(f"\nSaved plot: {plot_path}")


if __name__ == "__main__":
    import sys
    protocol = sys.argv[1] if len(sys.argv) > 1 else "compound"
    main(protocol)
