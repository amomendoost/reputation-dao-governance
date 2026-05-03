"""
Reputation Governance Simulation using cadCAD framework
========================================================
Equivalent to reputation_sim_v4.py but built on cadCAD (Zargham et al., 2018).
This satisfies the methodology committed to in the approved thesis proposal.

Architecture:
- A single master policy computes ALL transitions (since SUFs in the same PSUB
  see the same prev_state, we must compute new values once in the policy and
  unpack via simple SUFs).
- Six top-level state variables: rep, fut_mult, timestep, cum_correct,
  cum_decisions, cum_approved, cum_approved_good, metrics.
- Three scenarios: token (baseline), reputation (core), rep_futarchy_v2 (extension).
"""
import numpy as np
import pandas as pd
import os, time, json, hashlib
from cadCAD.configuration import Experiment
from cadCAD.configuration.utils import config_sim
from cadCAD.engine import ExecutionContext, ExecutionMode, Executor
from cadCAD import configs

del configs[:]

OUT = "/Users/alimomendoost/Library/Mobile Documents/iCloud~md~obsidian/Documents/thesis-brain/simulation"

N_AGENTS = 1000
T_DAYS = 365
N_MC_RUNS = 50

W_VOTE = 1
W_PROPOSE = 5
W_REVIEW = 3


# ========== Helpers (same as v4) ==========
def gini(w):
    s = np.sort(np.asarray(w, dtype=float))
    n = len(s)
    if s.sum() == 0: return 0.0
    return float((2 * np.sum(np.arange(1, n+1) * s) / (n * s.sum())) - (n + 1) / n)


def nakamoto(w):
    s = np.sort(np.asarray(w, dtype=float))[::-1]
    if s.sum() == 0: return len(w)
    return int(min(np.searchsorted(np.cumsum(s), 0.5 * s.sum()) + 1, len(w)))


def shannon_entropy(w):
    """H(t) = -Σ p_i log2(p_i). Higher = more decentralized."""
    s = np.asarray(w, dtype=float)
    total = s.sum()
    if total == 0: return 0.0
    p = s[s > 0] / total
    return float(-np.sum(p * np.log2(p)))


def normalized_entropy(w):
    """H(t) / log2(n_active). Returns value in [0, 1]."""
    s = np.asarray(w, dtype=float)
    n_active = int((s > 0).sum())
    if n_active <= 1: return 0.0
    H = shannon_entropy(s)
    return float(H / np.log2(n_active))


def herfindahl(w):
    """HHI = Σ p_i^2. Lower = more decentralized. Range: [1/n, 1]."""
    s = np.asarray(w, dtype=float)
    total = s.sum()
    if total == 0: return 0.0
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


def init_agents(n, attacker_pct=0.10):
    n_a = int(n * attacker_pct)
    pct_h = max(0.30, 0.70 - max(0, attacker_pct - 0.20))
    n_h = int(n * pct_h)
    n_s = max(0, n - n_h - n_a)
    n_h = n - n_s - n_a
    types = np.array(['honest']*n_h + ['selfish']*n_s + ['attacker']*n_a)
    np.random.shuffle(types)

    base_skill = np.where(
        types == 'honest', np.clip(np.random.normal(0.58, 0.08, n), 0.45, 0.85),
        np.where(types == 'selfish', np.clip(np.random.normal(0.52, 0.05, n), 0.40, 0.65),
                 np.clip(np.random.normal(0.45, 0.05, n), 0.30, 0.55)))
    return types, base_skill


_seeded_pids = set()
_population_per_pid = {}  # cache fresh agent populations per worker process

# ========== MASTER POLICY (computes the whole next-state) ==========
def p_master(params, substep, state_history, prev_state):
    n = N_AGENTS
    t = prev_state['timestep']
    pid = os.getpid()
    # On first call in this worker, reseed AND regenerate the agent population
    # so that each MC run has a different random initial structure (token
    # distribution, agent types, skills) — not just different behaviors.
    if pid not in _seeded_pids:
        _seeded_pids.add(pid)
        np.random.seed((pid * 31 + int(time.time() * 1e6)) & 0x7FFFFFFF)
        types_pid, skills_pid = init_agents(n, 0.10)
        tokens_pid = init_token_distribution(n)
        _population_per_pid[pid] = (types_pid, skills_pid, tokens_pid)
    types_pid, skills_pid, tokens_pid = _population_per_pid[pid]
    # Override prev_state with this run's fresh population
    types = types_pid
    skills = skills_pid
    tokens = tokens_pid if params['scenario'] == 'token' else prev_state['tokens']
    rep = prev_state['rep']
    fut_mult = prev_state['fut_mult']
    scenario = params['scenario']

    # Generate proposal
    quality = np.random.random() < 0.6
    difficulty = np.random.uniform(0, 0.5)
    correct_vote = 1 if quality else -1

    # Each agent decides activity, vote, dr
    active = np.zeros(n, dtype=bool)
    votes = np.zeros(n, dtype=int)
    dr = np.zeros(n)
    for i in range(n):
        tp = types[i]
        if tp == 'honest':
            prob = 0.40 if scenario == 'token' else 0.50
        elif tp == 'selfish':
            prob = 0.10 if scenario == 'token' else 0.20
        else:
            if scenario == 'token':
                prob = 0.0
            elif t < 90:
                prob = 0.75
            else:
                prob = 0.15
        if np.random.random() < prob:
            active[i] = True
            if scenario != 'token':
                if tp in ('attacker', 'honest'):
                    dr[i] = (W_VOTE * np.random.poisson(1.5) +
                             W_PROPOSE * (1 if np.random.random() < 0.05 else 0) +
                             W_REVIEW * (1 if np.random.random() < 0.15 else 0))
                else:
                    dr[i] = W_VOTE * np.random.poisson(1.0)
            if tp == 'attacker':
                votes[i] = -correct_vote
            else:
                eff_skill = skills[i] * (1 - difficulty) + 0.5 * difficulty
                votes[i] = correct_vote if (np.random.random() < eff_skill) else -correct_vote

    # Update reputation
    if scenario == 'token':
        new_rep = rep
    else:
        decay = 2 ** (-1.0 / params['tau'])
        new_rep = rep * decay + dr

    # Update futarchy multiplier
    new_fut_mult = fut_mult.copy() if scenario == 'rep_futarchy_v2' else fut_mult
    if scenario == 'rep_futarchy_v2':
        rep_sum = max(1.0, new_rep.sum())
        for i in range(n):
            if active[i]:
                was_correct = (votes[i] == correct_vote)
                rep_share = new_rep[i] / rep_sum
                amp = 1 + rep_share * params['kappa']
                if was_correct:
                    new_fut_mult[i] = min(params['fut_cap'],
                                          new_fut_mult[i] * (1 + params['alpha'] * 0.1 * amp))
                else:
                    new_fut_mult[i] = max(params['fut_floor'],
                                          new_fut_mult[i] * (1 - params['alpha'] * 0.1 * amp))

    # Compute weights
    if scenario == 'token':
        weights = tokens
    elif scenario == 'rep_futarchy_v2':
        rep_with_fut = new_rep * new_fut_mult
        total = rep_with_fut.sum()
        weights = rep_with_fut / total if total > 0 else np.ones(n) / n
    else:
        total = new_rep.sum()
        weights = new_rep / total if total > 0 else np.ones(n) / n

    # Decision
    cum_correct = prev_state['cum_correct']
    cum_decisions = prev_state['cum_decisions']
    cum_approved = prev_state['cum_approved']
    cum_approved_good = prev_state['cum_approved_good']

    if active.sum() > 0:
        collective_vote = float(np.sum(weights * votes))
        decision = 1 if collective_vote > 0 else -1
        cum_decisions += 1
        if decision == correct_vote:
            cum_correct += 1
        if decision == 1:
            cum_approved += 1
            if quality:
                cum_approved_good += 1

    metrics = {
        'gini': gini(weights),
        'nakamoto': nakamoto(weights),
        'entropy': shannon_entropy(weights),
        'entropy_norm': normalized_entropy(weights),
        'herfindahl': herfindahl(weights),
        'participation': float(active.sum()) / n,
        'attack_pwr': float(weights[types == 'attacker'].sum()),
        'decision_quality': cum_correct / max(1, cum_decisions),
        'project_success': cum_approved_good / max(1, cum_approved),
    }

    return {
        'new_rep': new_rep,
        'new_fut_mult': new_fut_mult,
        'new_cum_correct': cum_correct,
        'new_cum_decisions': cum_decisions,
        'new_cum_approved': cum_approved,
        'new_cum_approved_good': cum_approved_good,
        'new_metrics': metrics,
    }


# ========== Trivial unpacking SUFs ==========
def s_rep(p, ss, sh, prev, pi): return ('rep', pi['new_rep'])
def s_fut_mult(p, ss, sh, prev, pi): return ('fut_mult', pi['new_fut_mult'])
def s_cum_correct(p, ss, sh, prev, pi): return ('cum_correct', pi['new_cum_correct'])
def s_cum_decisions(p, ss, sh, prev, pi): return ('cum_decisions', pi['new_cum_decisions'])
def s_cum_approved(p, ss, sh, prev, pi): return ('cum_approved', pi['new_cum_approved'])
def s_cum_approved_good(p, ss, sh, prev, pi): return ('cum_approved_good', pi['new_cum_approved_good'])
def s_metrics(p, ss, sh, prev, pi): return ('metrics', pi['new_metrics'])
def s_timestep(p, ss, sh, prev, pi): return ('timestep', prev['timestep'] + 1)


def make_initial_state(attacker_pct=0.10, scenario='token'):
    types, skills = init_agents(N_AGENTS, attacker_pct)
    return {
        'rep': np.zeros(N_AGENTS),
        'fut_mult': np.ones(N_AGENTS),
        'types': types,
        'skills': skills,
        'tokens': init_token_distribution(N_AGENTS) if scenario == 'token' else np.zeros(N_AGENTS),
        'timestep': 0,
        'cum_correct': 0,
        'cum_decisions': 0,
        'cum_approved': 0,
        'cum_approved_good': 0,
        'metrics': {'gini': 0.0, 'nakamoto': 0, 'participation': 0.0,
                    'attack_pwr': 0.0, 'decision_quality': 0.0, 'project_success': 0.0},
    }


partial_state_update_blocks = [
    {
        'policies': {'master': p_master},
        'variables': {
            'rep': s_rep,
            'fut_mult': s_fut_mult,
            'cum_correct': s_cum_correct,
            'cum_decisions': s_cum_decisions,
            'cum_approved': s_cum_approved,
            'cum_approved_good': s_cum_approved_good,
            'metrics': s_metrics,
            'timestep': s_timestep,
        }
    }
]


def run_scenario(scenario, n_runs=N_MC_RUNS, attacker_pct=0.10, T=T_DAYS):
    del configs[:]
    initial_state = make_initial_state(attacker_pct=attacker_pct, scenario=scenario)
    sim_config = config_sim({
        'N': n_runs,
        'T': range(T),
        'M': {
            'tau': [90],
            'alpha': [0.5],
            'fut_cap': [2.0],
            'fut_floor': [0.3],
            'kappa': [10],
            'scenario': [scenario],
        }
    })
    exp = Experiment()
    exp.append_configs(
        initial_state=initial_state,
        partial_state_update_blocks=partial_state_update_blocks,
        sim_configs=sim_config,
    )
    exec_mode = ExecutionMode()
    exec_context = ExecutionContext(exec_mode.local_mode)
    sim = Executor(exec_context=exec_context, configs=exp.configs)
    raw_result, _, _ = sim.execute()
    return pd.DataFrame(raw_result)


def extract_metrics(df):
    df = df.copy()
    keys = ['gini', 'nakamoto', 'entropy', 'entropy_norm', 'herfindahl',
            'participation', 'attack_pwr', 'decision_quality', 'project_success']
    for k in keys:
        df[k] = df['metrics'].apply(lambda m: m.get(k, np.nan) if isinstance(m, dict) else np.nan)
    return df[['simulation', 'subset', 'run', 'timestep'] + keys]


if __name__ == '__main__':
    print("=" * 60)
    print(f"cadCAD Simulation: {N_MC_RUNS} MC runs × {T_DAYS} days × 3 scenarios")
    print("=" * 60)

    scenarios = ['token', 'reputation', 'rep_futarchy_v2']
    summaries = {}
    for sc in scenarios:
        print(f"\n>>> Scenario: {sc}")
        t0 = time.time()
        df = run_scenario(sc, n_runs=N_MC_RUNS)
        df_clean = extract_metrics(df)
        # Keep only the post-init steps (cadCAD includes timestep=0 initial state)
        last = df_clean[df_clean['timestep'] == T_DAYS]
        elapsed = time.time() - t0
        if len(last) == 0:
            print(f"  WARN: no rows at timestep={T_DAYS}; available range: "
                  f"{df_clean['timestep'].min()} to {df_clean['timestep'].max()}")
            last = df_clean[df_clean['timestep'] == df_clean['timestep'].max()]

        m = {
            'gini_mean': last['gini'].mean(),
            'gini_std': last['gini'].std(),
            'nakamoto_mean': last['nakamoto'].mean(),
            'attack_mean': last['attack_pwr'].mean(),
            'dq_mean': last['decision_quality'].mean(),
            'ps_mean': last['project_success'].mean(),
            'elapsed': elapsed,
        }
        summaries[sc] = m
        print(f"  Completed in {elapsed:.0f}s")
        print(f"  Gini = {m['gini_mean']:.3f} ± {m['gini_std']:.3f}")
        print(f"  Nakamoto = {m['nakamoto_mean']:.0f}")
        print(f"  Attack power = {m['attack_mean']:.4f}")
        print(f"  Decision quality = {m['dq_mean']:.3f}")
        print(f"  Project success = {m['ps_mean']:.3f}")

        df_clean.to_csv(os.path.join(OUT, f'cadcad_{sc}.csv'), index=False)

    print("\n" + "=" * 60)
    print("FINAL COMPARISON (Day 365, cadCAD)")
    print("=" * 60)
    for sc in scenarios:
        m = summaries[sc]
        print(f"  {sc:25s}: Gini={m['gini_mean']:.3f}  Nak={m['nakamoto_mean']:.0f}  "
              f"Atk={m['attack_mean']:.3f}  DQ={m['dq_mean']:.3f}")
