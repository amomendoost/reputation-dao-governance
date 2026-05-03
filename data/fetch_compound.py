"""
Fetch Compound Governance data from Ethereum mainnet.
Uses publicnode.com RPC (no API key needed).

Outputs:
  - compound_proposals.csv
  - compound_votes.csv

Usage:
    python3 fetch_compound.py
"""
import json
import time
import csv
import os
from web3 import Web3

OUT = os.path.dirname(os.path.abspath(__file__))
RPC = "https://ethereum.publicnode.com"

# Compound Governor Bravo (active since Aug 2021)
GOV_BRAVO = "0xc0Da02939E1441F497fd74F78cE7Decb17B66529"
# Compound Governor Alpha (predecessor, May 2020 - Aug 2021)
GOV_ALPHA = "0xc0Da01a04C3f3E0be433606045bB7017A7323E38"

# Deployment blocks (approximate)
ALPHA_START_BLOCK = 9_601_359   # ~ May 2020
BRAVO_START_BLOCK = 13_059_157  # ~ Aug 2021

# Event signatures (keccak256 of canonical signature)
EV_PROPOSAL_CREATED = "ProposalCreated(uint256,address,address[],uint256[],string[],bytes[],uint256,uint256,string)"
EV_VOTE_CAST_BRAVO = "VoteCast(address,uint256,uint8,uint256,string)"
EV_VOTE_CAST_ALPHA = "VoteCast(address,uint256,bool,uint256)"

CHUNK_SIZE = 50000  # blocks per getLogs call


def topic(sig):
    h = Web3.keccak(text=sig).hex()
    return h if h.startswith("0x") else "0x" + h


def fetch_logs(w3, address, topic0, from_block, to_block, chunk=CHUNK_SIZE):
    """Fetch logs in chunks to respect rate limits."""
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
            if len(batch) > 0 or current % 500_000 < chunk:
                print(f"    blocks {current:,}..{end:,}: +{len(batch)} (total {len(logs)})", flush=True)
            current = end + 1
            time.sleep(0.05)
        except Exception as e:
            err = str(e)[:80]
            print(f"    error at block {current}: {err}")
            if "limit" in err.lower() or "exceeded" in err.lower():
                # Reduce chunk and retry
                chunk = max(500, chunk // 2)
                print(f"    reducing chunk to {chunk}")
                time.sleep(2)
            else:
                # Skip block range on persistent error
                current = end + 1
    return logs


def parse_vote_cast_bravo(log):
    """Parse VoteCast(address voter, uint256 proposalId, uint8 support, uint256 votes, string reason)
    voter is indexed (topic1), rest is in data."""
    voter = "0x" + log["topics"][1].hex()[-40:]
    data = log["data"]
    if isinstance(data, bytes):
        data = data.hex()
    if data.startswith("0x"):
        data = data[2:]
    proposal_id = int(data[0:64], 16)
    support = int(data[64:128], 16)
    votes = int(data[128:192], 16)
    return {
        "block": log["blockNumber"],
        "tx": log["transactionHash"].hex() if hasattr(log["transactionHash"], 'hex') else log["transactionHash"],
        "voter": voter,
        "proposal_id": proposal_id,
        "support": support,  # 0=against, 1=for, 2=abstain
        "votes": votes,
    }


def parse_vote_cast_alpha(log):
    """VoteCast(address voter, uint256 proposalId, bool support, uint256 votes)
    No fields are indexed — all in data."""
    data = log["data"]
    if isinstance(data, bytes):
        data = data.hex()
    if data.startswith("0x"):
        data = data[2:]
    voter = "0x" + data[24:64]
    proposal_id = int(data[64:128], 16)
    support = int(data[128:192], 16)  # bool -> 0/1
    votes = int(data[192:256], 16)
    return {
        "block": log["blockNumber"],
        "tx": log["transactionHash"].hex() if hasattr(log["transactionHash"], 'hex') else log["transactionHash"],
        "voter": voter,
        "proposal_id": proposal_id,
        "support": 1 if support else 0,
        "votes": votes,
    }


def parse_proposal_created(log):
    """ProposalCreated has many fields; we just want id, proposer, block."""
    data = log["data"]
    if isinstance(data, bytes):
        data = data.hex()
    if data.startswith("0x"):
        data = data[2:]
    proposal_id = int(data[0:64], 16)
    proposer = "0x" + data[64+24:64+64]
    return {
        "block": log["blockNumber"],
        "tx": log["transactionHash"].hex() if hasattr(log["transactionHash"], 'hex') else log["transactionHash"],
        "proposal_id": proposal_id,
        "proposer": proposer,
    }


def save_csv(rows, fields, path):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"Saved: {path} ({len(rows)} rows)", flush=True)


def main():
    print(f"Connecting to {RPC} ...", flush=True)
    w3 = Web3(Web3.HTTPProvider(RPC, request_kwargs={"timeout": 30}))
    latest = w3.eth.block_number
    print(f"Latest block: {latest:,}\n", flush=True)

    bravo_partial = os.path.join(OUT, "compound_votes_bravo.csv")
    alpha_partial = os.path.join(OUT, "compound_votes_alpha.csv")
    props_partial = os.path.join(OUT, "compound_proposals_partial.csv")

    # ---------- VoteCast events (Bravo) ----------
    if not os.path.exists(bravo_partial):
        print("Fetching VoteCast events (Governor Bravo)...", flush=True)
        topic_vc_bravo = topic(EV_VOTE_CAST_BRAVO)
        logs_vc_bravo = fetch_logs(w3, GOV_BRAVO, topic_vc_bravo, BRAVO_START_BLOCK, latest)
        votes_bravo = [parse_vote_cast_bravo(l) for l in logs_vc_bravo]
        print(f"  Total Bravo votes: {len(votes_bravo)}\n", flush=True)
        save_csv(votes_bravo, ["block", "tx", "voter", "proposal_id", "support", "votes"], bravo_partial)
    else:
        print(f"Skipping Bravo votes (already saved at {bravo_partial})", flush=True)
        import pandas as pd
        votes_bravo = pd.read_csv(bravo_partial).to_dict("records")

    # ---------- VoteCast events (Alpha) ----------
    if not os.path.exists(alpha_partial):
        print("Fetching VoteCast events (Governor Alpha)...", flush=True)
        topic_vc_alpha = topic(EV_VOTE_CAST_ALPHA)
        logs_vc_alpha = fetch_logs(w3, GOV_ALPHA, topic_vc_alpha, ALPHA_START_BLOCK, BRAVO_START_BLOCK - 1)
        votes_alpha = [parse_vote_cast_alpha(l) for l in logs_vc_alpha]
        print(f"  Total Alpha votes: {len(votes_alpha)}\n", flush=True)
        save_csv(votes_alpha, ["block", "tx", "voter", "proposal_id", "support", "votes"], alpha_partial)
    else:
        print(f"Skipping Alpha votes (already saved at {alpha_partial})", flush=True)
        import pandas as pd
        votes_alpha = pd.read_csv(alpha_partial).to_dict("records")

    # Combined
    all_votes = list(votes_alpha) + list(votes_bravo)
    print(f"All votes combined: {len(all_votes)}", flush=True)
    save_csv(all_votes, ["block", "tx", "voter", "proposal_id", "support", "votes"],
             os.path.join(OUT, "compound_votes.csv"))

    # ---------- ProposalCreated events ----------
    if not os.path.exists(props_partial):
        print("\nFetching ProposalCreated events...", flush=True)
        topic_pc = topic(EV_PROPOSAL_CREATED)
        props_alpha = fetch_logs(w3, GOV_ALPHA, topic_pc, ALPHA_START_BLOCK, BRAVO_START_BLOCK - 1)
        props_bravo = fetch_logs(w3, GOV_BRAVO, topic_pc, BRAVO_START_BLOCK, latest)
        all_props = [parse_proposal_created(l) for l in props_alpha + props_bravo]
        print(f"Total proposals: {len(all_props)}", flush=True)
        save_csv(all_props, ["block", "tx", "proposal_id", "proposer"], props_partial)

    # Final consolidated proposals file
    import pandas as pd
    p = pd.read_csv(props_partial)
    p.to_csv(os.path.join(OUT, "compound_proposals.csv"), index=False)
    print(f"Saved: compound_proposals.csv ({len(p)} rows)", flush=True)

    print("\nDone.", flush=True)


if __name__ == "__main__":
    main()
