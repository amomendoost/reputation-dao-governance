"""
Test how decay half-life (τ) affects reputation distribution
on real Compound data.
"""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = os.path.dirname(os.path.abspath(__file__))
SECS_PER_BLOCK = 12.0
W_VOTE = 1
W_PROPOSE = 5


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


def block_to_day(block, ref_block):
    return (block - ref_block) * SECS_PER_BLOCK / 86400.0


def run_with_tau(votes_df, props_df, tau_days, snapshot_days):
    decay_per_day = 2 ** (-1.0 / tau_days)
    events = []
    for _, r in votes_df.iterrows():
        events.append((r["block"], r["voter"].lower(), W_VOTE))
    for _, r in props_df.iterrows():
        events.append((r["block"], r["proposer"].lower(), W_PROPOSE))
    events.sort(key=lambda x: x[0])
    if not events:
        return {}

    ref_block = events[0][0]
    events_day = [(block_to_day(b, ref_block), a, g) for b, a, g in events]

    rep = {}
    last_decay_day = 0.0
    snapshots = {}
    sorted_snaps = sorted(snapshot_days)
    snap_idx = 0

    for ev_day, addr, gain in events_day:
        while snap_idx < len(sorted_snaps) and sorted_snaps[snap_idx] <= ev_day:
            snap_day = sorted_snaps[snap_idx]
            dt = snap_day - last_decay_day
            decay = decay_per_day ** dt if dt > 0 else 1.0
            snap = {a: r * decay for a, r in rep.items() if r * decay > 1e-9}
            snapshots[snap_day] = snap
            snap_idx += 1

        dt = ev_day - last_decay_day
        if dt > 0:
            decay = decay_per_day ** dt
            for a in list(rep.keys()):
                rep[a] *= decay
        last_decay_day = ev_day
        rep[addr] = rep.get(addr, 0) + gain

    while snap_idx < len(sorted_snaps):
        snap_day = sorted_snaps[snap_idx]
        dt = snap_day - last_decay_day
        decay = decay_per_day ** dt if dt > 0 else 1.0
        snap = {a: r * decay for a, r in rep.items() if r * decay > 1e-9}
        snapshots[snap_day] = snap
        snap_idx += 1

    return snapshots


def main(protocol="compound"):
    votes = pd.read_csv(os.path.join(OUT, f"{protocol}_votes.csv"),
                       dtype={"votes": "object"})
    votes["votes"] = votes["votes"].astype(float)
    props_path = os.path.join(OUT, f"{protocol}_proposals.csv")
    props = pd.read_csv(props_path) if os.path.exists(props_path) else pd.DataFrame(columns=["block", "proposer"])

    votes = votes.sort_values("block").reset_index(drop=True)
    first_block = votes["block"].iloc[0]
    last_block = votes["block"].iloc[-1]
    total_days = (last_block - first_block) * SECS_PER_BLOCK / 86400.0
    snapshot_days = list(range(30, int(total_days) + 30, 30))

    taus = [30, 60, 90, 120, 180, 365]
    results = {}
    for tau in taus:
        print(f"Running τ={tau}d...")
        snaps = run_with_tau(votes, props, tau, snapshot_days)
        results[tau] = []
        for day in sorted(snaps.keys()):
            vals = list(snaps[day].values())
            if not vals:
                continue
            results[tau].append({
                "day": day,
                "gini": gini(vals),
                "nakamoto": nakamoto(vals),
                "n_active": len(vals),
                "top10": np.sort(vals)[::-1][:10].sum() / sum(vals) if sum(vals) > 0 else 0,
            })

    # Save
    rows = []
    for tau, snaps in results.items():
        for s in snaps:
            rows.append({"tau": tau, **s})
    df = pd.DataFrame(rows)
    csv_path = os.path.join(OUT, f"tau_sensitivity_{protocol}.csv")
    df.to_csv(csv_path, index=False)
    print(f"\nSaved: {csv_path}")

    # Plot
    fig, axes = plt.subplots(1, 3, figsize=(18, 5))
    months_max = max(s["day"] for snaps in results.values() for s in snaps) / 30
    colors = plt.cm.viridis(np.linspace(0, 1, len(taus)))
    for i, tau in enumerate(taus):
        snaps = results[tau]
        months = [s["day"] / 30 for s in snaps]
        axes[0].plot(months, [s["gini"] for s in snaps], "-", color=colors[i], lw=2, label=f"τ={tau}d")
        axes[1].plot(months, [s["nakamoto"] for s in snaps], "-", color=colors[i], lw=2, label=f"τ={tau}d")
        axes[2].plot(months, [s["top10"]*100 for s in snaps], "-", color=colors[i], lw=2, label=f"τ={tau}d")

    axes[0].set_xlabel("Months"); axes[0].set_ylabel("Gini")
    axes[0].set_title(f"{protocol.capitalize()}: Gini vs τ", fontweight="bold")
    axes[0].legend(); axes[0].grid(True, alpha=0.3); axes[0].set_ylim(0, 1)

    axes[1].set_xlabel("Months"); axes[1].set_ylabel("Nakamoto")
    axes[1].set_title(f"{protocol.capitalize()}: Nakamoto vs τ", fontweight="bold")
    axes[1].legend(); axes[1].grid(True, alpha=0.3); axes[1].set_yscale("log")

    axes[2].set_xlabel("Months"); axes[2].set_ylabel("Top-10 power (%)")
    axes[2].set_title(f"{protocol.capitalize()}: Top-10 vs τ", fontweight="bold")
    axes[2].legend(); axes[2].grid(True, alpha=0.3)

    plt.tight_layout()
    plot_path = os.path.join(OUT, f"tau_sensitivity_{protocol}.png")
    plt.savefig(plot_path, dpi=200, bbox_inches="tight")
    print(f"Saved plot: {plot_path}")

    # Print final state
    print(f"\n{'='*60}\nFINAL (last snapshot)\n{'='*60}")
    for tau in taus:
        last = results[tau][-1] if results[tau] else None
        if last:
            print(f"  τ={tau:3d}d: Gini={last['gini']:.3f}  Nak={last['nakamoto']:3d}  Top-10={last['top10']*100:.1f}%  Active={last['n_active']}")


if __name__ == "__main__":
    import sys
    protocol = sys.argv[1] if len(sys.argv) > 1 else "compound"
    main(protocol)
