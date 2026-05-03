"""
Build the live delegation graph for each DAO from DelegateChanged events
and compute centrality measures.

Each address has at most one current delegate at any time. We replay the
event stream to obtain the latest delegation state per delegator. The
graph is then a directed bipartite-leaning structure:
    delegator -> delegate

We compute:
    - in-degree per delegate (number of distinct delegators)
    - in-degree Gini, top-k share, and HHI
    - eigenvector centrality on the directed delegation graph
    - top-30 by in-degree and their share of all delegations
    - share of delegators that are themselves delegates (chained delegation)

These measures complement the participation concentration (PC) and
delegation concentration (DC) reported in the main paper.
"""

import os

import numpy as np
import pandas as pd

OUT = os.path.dirname(os.path.abspath(__file__))

ZERO = "0x0000000000000000000000000000000000000000"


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


def herfindahl(values):
    s = np.asarray(values, dtype=float)
    total = s.sum()
    if total == 0:
        return 0.0
    p = s / total
    return float(np.sum(p ** 2))


def replay_to_latest_state(df):
    """Given a DataFrame of DelegateChanged events sorted by block,
    return a dict {delegator: current_delegate}. Self-delegations are kept;
    only delegations to the zero address are dropped (they revoke voting).
    """
    df = df.sort_values("block").reset_index(drop=True)
    state = {}
    for _, r in df.iterrows():
        d = r["delegator"].lower()
        to = r["to_delegate"].lower()
        if to == ZERO:
            state.pop(d, None)
        else:
            state[d] = to
    return state


def build_graph_metrics(state, dao):
    """state: {delegator: delegate}. Returns metrics dict."""
    if not state:
        return None
    # In-degree per delegate
    from collections import Counter
    in_deg_counter = Counter(state.values())

    # All delegators and delegates
    delegators = set(state.keys())
    delegates = set(in_deg_counter.keys())

    # In-degree array (one per delegate)
    in_deg = np.array(list(in_deg_counter.values()), dtype=float)

    # Top-30 by in-degree
    top30 = sorted(in_deg, reverse=True)[:30]
    top30_share = sum(top30) / in_deg.sum() if in_deg.sum() > 0 else 0.0

    # Self-delegations
    self_delegators = sum(1 for d, t in state.items() if d == t)

    # Cross-delegation: how many delegators delegate to addresses that
    # are themselves delegators (chained delegation)
    chained = sum(1 for d, t in state.items() if t in delegators and d != t)

    # Eigenvector centrality via power iteration on transposed adjacency
    # (delegate -> sum of in-deg from each delegator), but for a graph
    # where most delegators are leaves this reduces to weighted in-degree.
    # We compute it on the subgraph of delegates only, where edges go
    # delegate1 -> delegate2 if delegate1's tokens are delegated to delegate2.
    delegate_subgraph_edges = [(d, t) for d, t in state.items()
                               if d in delegates and t in delegates]
    if delegate_subgraph_edges:
        nodes = sorted(set(n for e in delegate_subgraph_edges for n in e))
        idx = {n: i for i, n in enumerate(nodes)}
        n = len(nodes)
        A = np.zeros((n, n))
        for s_, t_ in delegate_subgraph_edges:
            A[idx[s_], idx[t_]] += 1
        # Eigenvector centrality of right-stochastic-ish matrix
        if n > 1 and A.sum() > 0:
            v = np.ones(n) / n
            for _ in range(200):
                v_new = A.T @ v
                norm = np.linalg.norm(v_new)
                if norm < 1e-12:
                    break
                v_new /= norm
                if np.linalg.norm(v_new - v) < 1e-9:
                    break
                v = v_new
            ec = v
            ec_gini = gini(np.abs(ec))
            ec_top30 = top_k_share(np.abs(ec), 30)
        else:
            ec_gini = float("nan")
            ec_top30 = float("nan")
    else:
        ec_gini = float("nan")
        ec_top30 = float("nan")

    return {
        "dao": dao,
        "n_delegators": len(delegators),
        "n_delegates": len(delegates),
        "self_delegations": self_delegators,
        "chained_delegations": chained,
        "in_degree_gini": gini(in_deg),
        "in_degree_top30": top30_share,
        "in_degree_HHI": herfindahl(in_deg),
        "eigenvec_centrality_gini": ec_gini,
        "eigenvec_centrality_top30": ec_top30,
    }


def analyse(dao):
    path = os.path.join(OUT, f"{dao}_delegations.csv")
    if not os.path.exists(path):
        print(f"[{dao}] missing {path}; run fetch_delegations.py first")
        return None
    df = pd.read_csv(path)
    state = replay_to_latest_state(df)
    return build_graph_metrics(state, dao)


def main():
    rows = []
    for dao in ["compound", "uniswap", "ens", "aave"]:
        m = analyse(dao)
        if m:
            rows.append(m)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "delegation_graph_metrics.csv"), index=False)

    print("=" * 110)
    print(f"{'DAO':<10} {'#Delegators':>12} {'#Delegates':>11} "
          f"{'Self-deleg':>11} {'Chained':>10} "
          f"{'InDeg-Gini':>11} {'InDeg-Top30':>13} {'InDeg-HHI':>10} "
          f"{'EigenG':>8}")
    print("=" * 110)
    for r in rows:
        print(f"{r['dao']:<10} {r['n_delegators']:>12,} {r['n_delegates']:>11,} "
              f"{r['self_delegations']:>11,} {r['chained_delegations']:>10,} "
              f"{r['in_degree_gini']:>11.3f} {r['in_degree_top30']:>13.3f} "
              f"{r['in_degree_HHI']:>10.4f} "
              f"{r['eigenvec_centrality_gini']:>8.3f}")

    print("\nInterpretation:")
    print("  #Delegators            : addresses with an active delegation")
    print("  #Delegates             : distinct addresses receiving any delegation")
    print("  Self-deleg             : delegators who delegate to themselves")
    print("  Chained                : delegators who delegate to another delegator")
    print("  InDeg-Gini             : Gini of in-degree per delegate (graph centralisation)")
    print("  InDeg-Top30            : share of all delegations going to top-30 delegates")
    print("  InDeg-HHI              : Herfindahl of in-degree distribution")
    print("  EigenG                 : Gini of eigenvector centrality on delegate→delegate subgraph")


if __name__ == "__main__":
    main()
