"""
Extract DelegateChanged events from the governance-token contracts of
Compound, Uniswap, ENS, and Aave. The COMP-style token used by all four
DAOs emits a single event whenever a token holder changes their
delegate:

    event DelegateChanged(
        address indexed delegator,
        address indexed fromDelegate,
        address indexed toDelegate
    );

Output for each DAO:
    {dao}_delegations.csv
    columns: block, tx, delegator, from_delegate, to_delegate

Usage:
    python3 fetch_delegations.py [dao]
"""

import csv
import os
import sys
import time

from web3 import Web3

OUT = os.path.dirname(os.path.abspath(__file__))
RPC = "https://ethereum.publicnode.com"

# Governance-token contracts
TOKENS = {
    "compound": {
        "address": "0xc00e94Cb662C3520282E6f5717214004A7f26888",
        "deploy_block": 9_601_359,
    },
    "uniswap": {
        "address": "0x1f9840a85d5aF5bf1D1762F925BDADdC4201F984",
        "deploy_block": 10_861_674,
    },
    "ens": {
        "address": "0xC18360217D8F7Ab5e7c516566761Ea12Ce7F9D72",
        "deploy_block": 13_533_418,
    },
    "aave": {
        "address": "0x7Fc66500c84A76Ad7e9c93437bFc5Ac33E2DDaE9",
        "deploy_block": 10_926_829,
    },
}

EV_DELEGATE_CHANGED = "DelegateChanged(address,address,address)"
CHUNK = 50_000


def topic(sig):
    h = Web3.keccak(text=sig).hex()
    return h if h.startswith("0x") else "0x" + h


def fetch_logs(w3, address, topic0, from_block, to_block, chunk=CHUNK):
    logs = []
    current = from_block
    while current <= to_block:
        end = min(current + chunk - 1, to_block)
        try:
            batch = w3.eth.get_logs({
                "address": Web3.to_checksum_address(address),
                "fromBlock": current,
                "toBlock": end,
                "topics": [topic0],
            })
            logs.extend(batch)
            if batch or current % 500_000 < chunk:
                print(f"    blocks {current:,}..{end:,}: +{len(batch)} (total {len(logs)})", flush=True)
            current = end + 1
            time.sleep(0.05)
        except Exception as e:
            err = str(e)[:120]
            print(f"    error at block {current}: {err}")
            if "limit" in err.lower() or "exceeded" in err.lower() or "many" in err.lower():
                chunk = max(500, chunk // 2)
                print(f"    reducing chunk to {chunk}")
                time.sleep(2)
            else:
                current = end + 1
    return logs


def parse_delegate_changed(log):
    """All three address parameters are indexed → in topics[1..3]."""
    delegator = "0x" + log["topics"][1].hex()[-40:]
    from_delegate = "0x" + log["topics"][2].hex()[-40:]
    to_delegate = "0x" + log["topics"][3].hex()[-40:]
    return {
        "block": log["blockNumber"],
        "tx": log["transactionHash"].hex() if hasattr(log["transactionHash"], "hex") else log["transactionHash"],
        "delegator": delegator,
        "from_delegate": from_delegate,
        "to_delegate": to_delegate,
    }


def fetch_for_dao(dao):
    info = TOKENS[dao]
    out_path = os.path.join(OUT, f"{dao}_delegations.csv")
    if os.path.exists(out_path):
        print(f"[{dao}] already exists at {out_path}; skipping")
        return
    print(f"[{dao}] connecting to {RPC} ...", flush=True)
    w3 = Web3(Web3.HTTPProvider(RPC, request_kwargs={"timeout": 30}))
    latest = w3.eth.block_number
    print(f"[{dao}] latest block: {latest:,}", flush=True)
    print(f"[{dao}] fetching DelegateChanged from {info['address']}", flush=True)

    logs = fetch_logs(w3, info["address"], topic(EV_DELEGATE_CHANGED),
                     info["deploy_block"], latest)
    rows = [parse_delegate_changed(l) for l in logs]
    print(f"[{dao}] total: {len(rows)}", flush=True)

    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["block", "tx", "delegator",
                                          "from_delegate", "to_delegate"])
        w.writeheader()
        w.writerows(rows)
    print(f"[{dao}] saved → {out_path}\n", flush=True)


def main():
    daos = [sys.argv[1]] if len(sys.argv) > 1 else list(TOKENS.keys())
    for dao in daos:
        if dao not in TOKENS:
            print(f"Unknown DAO: {dao}")
            continue
        fetch_for_dao(dao)


if __name__ == "__main__":
    main()
