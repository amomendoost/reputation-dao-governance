"""
Aave's AAVE token uses a different DelegateChanged signature:

    event DelegateChanged(
        address indexed delegator,
        address indexed delegatee,
        DelegationType delegationType  // 0 = VOTING, 1 = PROPOSITION
    );

The COMP-style signature DelegateChanged(address,address,address) does
not match. We use DelegateChanged(address,address,uint8) here. Voting
delegations correspond to delegationType == 0.
"""

import csv
import os
import time

from web3 import Web3

OUT = os.path.dirname(os.path.abspath(__file__))
RPC = "https://ethereum.publicnode.com"

AAVE_TOKEN = "0x7Fc66500c84A76Ad7e9c93437bFc5Ac33E2DDaE9"
AAVE_DEPLOY_BLOCK = 10_926_829
EVENT_SIG = "DelegateChanged(address,address,uint8)"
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
            if any(k in err.lower() for k in ("limit", "exceeded", "many")):
                chunk = max(500, chunk // 2)
                print(f"    reducing chunk to {chunk}")
                time.sleep(2)
            else:
                current = end + 1
    return logs


def parse_aave_delegate_changed(log):
    """Two indexed addresses + uint8 delegationType in data."""
    delegator = "0x" + log["topics"][1].hex()[-40:]
    delegatee = "0x" + log["topics"][2].hex()[-40:]
    data = log["data"]
    if isinstance(data, bytes):
        data = data.hex()
    if data.startswith("0x"):
        data = data[2:]
    delegation_type = int(data[0:64], 16)
    return {
        "block": log["blockNumber"],
        "tx": log["transactionHash"].hex() if hasattr(log["transactionHash"], "hex") else log["transactionHash"],
        "delegator": delegator,
        "to_delegate": delegatee,
        "delegation_type": delegation_type,  # 0 = VOTING, 1 = PROPOSITION
    }


def main():
    print(f"Fetching Aave DelegateChanged from {AAVE_TOKEN}", flush=True)
    w3 = Web3(Web3.HTTPProvider(RPC, request_kwargs={"timeout": 30}))
    latest = w3.eth.block_number
    print(f"Latest block: {latest:,}", flush=True)

    logs = fetch_logs(w3, AAVE_TOKEN, topic(EVENT_SIG),
                     AAVE_DEPLOY_BLOCK, latest)
    rows = [parse_aave_delegate_changed(l) for l in logs]
    print(f"Total events: {len(rows)} (both VOTING and PROPOSITION delegations)", flush=True)

    voting_only = [r for r in rows if r["delegation_type"] == 0]
    print(f"VOTING delegations only: {len(voting_only)}", flush=True)

    # Save VOTING delegations in the format compatible with delegation_graph.py
    out_rows = [{
        "block": r["block"],
        "tx": r["tx"],
        "delegator": r["delegator"],
        "from_delegate": "0x0000000000000000000000000000000000000000",  # not in event
        "to_delegate": r["to_delegate"],
    } for r in voting_only]

    out_path = os.path.join(OUT, "aave_delegations.csv")
    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["block", "tx", "delegator",
                                          "from_delegate", "to_delegate"])
        w.writeheader()
        w.writerows(out_rows)
    print(f"Saved → {out_path}", flush=True)


if __name__ == "__main__":
    main()
