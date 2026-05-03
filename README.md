# Reputation-Based Governance in Decentralised Autonomous Organisations

Replication package for the manuscript **"Reputation-Based Governance in Decentralised Autonomous Organisations: Why Participation Structure Matters"**.

This repository contains the agent-based simulation, the counterfactual analysis, the on-chain data extraction scripts, and the raw governance data for four major Ethereum DAOs (Compound, Uniswap, ENS, Aave) used in the paper.

## Contents

```
reputation-dao-governance/
├── simulation/           Agent-based simulation in cadCAD + plotting + statistical tests
├── data/                 Counterfactual analysis + on-chain data + extraction scripts
├── figures/              Camera-ready figures (Figures 1–4)
├── paper/                Final manuscript (added on acceptance)
├── requirements.txt      Pinned Python package versions
└── LICENSE               MIT
```

## Headline numbers

The mechanism we evaluate combines an effort-weighted reputation acquisition rule with an exponential decay schedule. Applied counterfactually to the complete on-chain governance histories of four major DAOs (115,559 vote events, 953 proposals, 41,586 unique voters), it produces:

| DAO | Voters | Token Gini | Reputation Gini | Top-10 share (token → rep) |
|-----|-------:|-----------:|----------------:|-----------:|
| Compound | 4,596 | 0.986 | 0.964 | 31.9% → 36.1% |
| Uniswap | 23,482 | 0.998 | 0.896 | 32.8% → 1.7% |
| ENS | 3,860 | 0.988 | 0.891 | 40.1% → 9.7% |
| Aave | 9,668 | 0.995 | 0.799 | 52.7% → 22.7% |

The redistributive effect is substantial in three of the four DAOs but weak in Compound, which has the highest delegate concentration ratio (DCR = 0.231) of the four protocols. The boundary condition that organises this heterogeneity is summarised in the paper.

## Requirements

- Python 3.10 or later
- See `requirements.txt` for the pinned package versions: `numpy`, `pandas`, `scipy`, `matplotlib`, `cadCAD`.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Reproducing the paper

The CSV outputs produced by each step are checked into the repository, so the figures and tables can be regenerated without re-running the slow simulation/data-extraction stages. To reproduce a single output, run only the corresponding step.

### Table 3 and Figure 1 — simulation core results

```bash
cd simulation
python reputation_sim_cadcad.py        # ~3 minutes per scenario × 2 scenarios
python plot_cadcad.py                  # writes cadcad_core.png
```

The script writes one CSV per scenario (`cadcad_token.csv`, `cadcad_reputation.csv`) containing the full per-run, per-day metric trajectory across the 50 Monte Carlo replications.

### Tables 4 and 5 and Figure 2 — counterfactual analysis

```bash
cd data
python counterfactual.py compound      # ~2 minutes
python counterfactual.py uniswap
python counterfactual.py ens
python counterfactual.py aave
python compare_all_daos.py             # writes ../figures/all_daos_comparison.png
```

Each invocation produces `counterfactual_<dao>.csv` containing the actual and counterfactual concentration metrics at thirty-day snapshots. The DCR robustness numbers reported in Table 5 are computed inside `compare_all_daos.py`.

### Table 6 and Figure 3 — τ sensitivity on real DAO data

```bash
cd data
python tau_sensitivity.py compound
python tau_sensitivity.py uniswap
python tau_sensitivity.py ens
python tau_sensitivity.py aave
python compare_all_daos.py             # also writes ../figures/all_daos_tau.png
```

### Table 7 — attacker stress test

The attacker stress test is produced by re-invoking the simulation with varying attacker shares (5, 10, 20, 30, 50%); see the `attacker_pct` parameter in `reputation_sim_cadcad.run_scenario()`.

### Section 4.3 — fixed-activity robustness

```bash
cd simulation
python fixed_activity_sim.py
```

Verifies that the redistribution result is not driven by the activity-rate asymmetry between scenarios. Output: `fixed_activity_results.csv`.

### Section 4.4 — behavioural-equivalence bounds

```bash
cd data
python bounds_analysis.py
```

Recomputes the counterfactual under engagement (×1.5) and disengagement (×0.5) multipliers applied to the bottom 50% of voters. Output: `bounds_analysis_results.csv`.

### Section 5.4 — statistical tests

```bash
cd simulation
python statistical_tests.py
```

Runs Welch's t-test, Mann–Whitney U, and Cohen's d on both the simulation and counterfactual results. Outputs: `statistical_tests.csv`, `statistical_tests_real.csv`.

### Figure 4 — moderation framework diagram

```bash
cd simulation
python figure5_framework.py
```

## Re-extracting raw on-chain data

The CSVs in `data/` (`compound_votes.csv`, `uniswap_votes.csv`, etc.) are checked in directly, so data extraction is not required to reproduce any of the paper's results. To re-extract from a public Ethereum RPC node, set the `RPC_URL` environment variable and run the corresponding fetch script:

```bash
export RPC_URL=https://your-eth-rpc-endpoint
python fetch_compound.py
python fetch_uniswap.py
python fetch_aave.py
python fetch_ens.py
```

The Governor contract addresses are documented at the top of each fetch script.

## Datasets

| File | Events | Source |
|---|---:|---|
| `compound_votes.csv` | 16,305 | Compound Governor (Alpha + Bravo) |
| `compound_proposals.csv` | 377 | Compound Governor proposal events |
| `uniswap_votes.csv` | 61,612 | Uniswap Governor Alpha + Bravo |
| `uniswap_proposals.csv` | 90 | Uniswap Governor proposal events |
| `ens_votes.csv` | 10,144 | ENS Governor |
| `ens_proposals.csv` | 69 | ENS Governor proposal events |
| `aave_votes.csv` | 27,498 | Aave Governance V2 |
| `aave_proposals.csv` | 417 | Aave Governance V2 proposal events |

Total: 115,559 vote events and 953 proposals across the four protocols.

## Citation

If you use this code or data, please cite the paper as:

```
[Citation will be added once the paper is published.]
```

## License

The code in this repository is released under the MIT licence (see `LICENSE`). The on-chain data is publicly available from the Ethereum blockchain and is provided here for convenience; no additional licence is asserted over the underlying records.
