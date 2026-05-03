"""
Statistical tests for the simulation results.
Compares scenarios pairwise using:
- Welch's t-test (means, unequal variance)
- Mann-Whitney U test (non-parametric)
- Cohen's d (effect size)
"""
import os
import numpy as np
import pandas as pd
from scipy import stats

OUT = os.path.dirname(os.path.abspath(__file__))


def cohens_d(x, y):
    """Cohen's d effect size."""
    nx, ny = len(x), len(y)
    sx2, sy2 = np.var(x, ddof=1), np.var(y, ddof=1)
    pooled_std = np.sqrt(((nx - 1) * sx2 + (ny - 1) * sy2) / (nx + ny - 2))
    if pooled_std == 0:
        return 0.0
    return (np.mean(x) - np.mean(y)) / pooled_std


def interpret_d(d):
    a = abs(d)
    if a < 0.2: return "negligible"
    if a < 0.5: return "small"
    if a < 0.8: return "medium"
    return "large"


def compare(x, y, label):
    """Run t-test, Mann-Whitney, and Cohen's d. Return dict."""
    t_stat, t_p = stats.ttest_ind(x, y, equal_var=False)
    try:
        u_stat, u_p = stats.mannwhitneyu(x, y, alternative='two-sided')
    except ValueError:
        u_stat, u_p = np.nan, np.nan
    d = cohens_d(x, y)
    return {
        'comparison': label,
        'mean_a': np.mean(x), 'mean_b': np.mean(y),
        'std_a': np.std(x, ddof=1), 'std_b': np.std(y, ddof=1),
        'n_a': len(x), 'n_b': len(y),
        't_stat': t_stat, 't_p': t_p,
        'u_stat': u_stat, 'u_p': u_p,
        'cohens_d': d, 'effect': interpret_d(d),
    }


def main():
    print("=" * 80)
    print("STATISTICAL TESTS — Simulation Results")
    print("=" * 80)

    # Load cadCAD results
    scenarios = ['token', 'reputation', 'rep_futarchy_v2']
    data = {}
    for sc in scenarios:
        path = os.path.join(OUT, f'cadcad_{sc}.csv')
        if not os.path.exists(path):
            print(f"WARN: {path} not found; trying NumPy v4 results")
            return
        df = pd.read_csv(path)
        # Final timestep per run
        last = df.sort_values(['run', 'timestep']).groupby('run').tail(1)
        data[sc] = last

    metrics = ['gini', 'nakamoto', 'attack_pwr', 'decision_quality',
               'project_success', 'participation']

    rows = []
    print(f"\n{'Metric':<20} {'Comparison':<35} {'p-value':<12} {'Cohen d':<10} {'Effect':<10}")
    print("-" * 90)

    for metric in metrics:
        # Token vs Reputation
        x = data['token'][metric].dropna().values
        y = data['reputation'][metric].dropna().values
        r = compare(x, y, f'{metric}: token vs rep')
        rows.append(r)
        print(f"{metric:<20} {'token vs rep':<35} "
              f"{r['t_p']:<12.4g} {r['cohens_d']:<10.3f} {r['effect']:<10}")

        # Reputation vs Rep+Futarchy
        x = data['reputation'][metric].dropna().values
        y = data['rep_futarchy_v2'][metric].dropna().values
        r = compare(x, y, f'{metric}: rep vs rep+fut')
        rows.append(r)
        print(f"{metric:<20} {'rep vs rep+fut':<35} "
              f"{r['t_p']:<12.4g} {r['cohens_d']:<10.3f} {r['effect']:<10}")

        # Token vs Rep+Futarchy
        x = data['token'][metric].dropna().values
        y = data['rep_futarchy_v2'][metric].dropna().values
        r = compare(x, y, f'{metric}: token vs rep+fut')
        rows.append(r)
        print(f"{metric:<20} {'token vs rep+fut':<35} "
              f"{r['t_p']:<12.4g} {r['cohens_d']:<10.3f} {r['effect']:<10}")

    df_results = pd.DataFrame(rows)
    df_results.to_csv(os.path.join(OUT, 'statistical_tests.csv'), index=False)
    print(f"\nSaved: {os.path.join(OUT, 'statistical_tests.csv')}")

    # Summary table for thesis
    print(f"\n{'='*80}\nKEY FINDINGS (p < 0.001 means highly significant)\n{'='*80}")
    sig = df_results[df_results['t_p'] < 0.001]
    print(f"\n{len(sig)} of {len(df_results)} comparisons highly significant (p<0.001)")

    # Real-data counterfactual tests
    print(f"\n{'='*80}\nReal-data counterfactual tests (Token vs Reputation)\n{'='*80}")
    real_rows = []
    for dao in ['compound', 'uniswap', 'ens', 'aave']:
        path = os.path.join(OUT, 'real_data', f'counterfactual_{dao}.csv')
        if not os.path.exists(path):
            continue
        df = pd.read_csv(path)
        # Compare gini distributions across snapshots
        r = compare(df['tok_gini'].dropna(), df['rep_gini'].dropna(),
                    f'{dao}: tok_gini vs rep_gini')
        r['dao'] = dao
        real_rows.append(r)
        print(f"  {dao:<10}: t-test p={r['t_p']:.4g}, Cohen d={r['cohens_d']:.3f} ({r['effect']})")

    pd.DataFrame(real_rows).to_csv(os.path.join(OUT, 'statistical_tests_real.csv'), index=False)


if __name__ == '__main__':
    main()
