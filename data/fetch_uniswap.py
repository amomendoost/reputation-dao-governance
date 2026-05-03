"""
Fetch Uniswap Governance data from Ethereum mainnet.
Uses publicnode.com RPC (no API key needed).
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_compound as base
from web3 import Web3
import csv

OUT = os.path.dirname(os.path.abspath(__file__))

# Uniswap GovernorBravo (replaced original GovernorAlpha)
GOV_BRAVO_UNI = "0x408ED6354d4973f66138C91495F2f2FCbd8724C3"
# Earlier Uniswap GovernorAlpha
GOV_ALPHA_UNI = "0xC4e172459f1E7939D522503B81AFAaC1014CE6F6"

# Approximate deployment blocks
ALPHA_START_BLOCK_UNI = 10_861_674   # Sep 2020
BRAVO_START_BLOCK_UNI = 13_323_236   # Oct 2021


def main():
    w3 = Web3(Web3.HTTPProvider(base.RPC, request_kwargs={"timeout": 30}))
    latest = w3.eth.block_number
    print(f"Latest block: {latest:,}\n")

    print("Uniswap VoteCast events (Governor Bravo)...")
    topic_vc_bravo = base.topic(base.EV_VOTE_CAST_BRAVO)
    logs_vc_bravo = base.fetch_logs(w3, GOV_BRAVO_UNI, topic_vc_bravo, BRAVO_START_BLOCK_UNI, latest)
    votes_bravo = [base.parse_vote_cast_bravo(l) for l in logs_vc_bravo]

    print("\nUniswap VoteCast events (Governor Alpha)...")
    topic_vc_alpha = base.topic(base.EV_VOTE_CAST_ALPHA)
    logs_vc_alpha = base.fetch_logs(w3, GOV_ALPHA_UNI, topic_vc_alpha, ALPHA_START_BLOCK_UNI, BRAVO_START_BLOCK_UNI - 1)
    votes_alpha = [base.parse_vote_cast_alpha(l) for l in logs_vc_alpha]

    all_votes = votes_alpha + votes_bravo
    print(f"\nTotal Uniswap votes: {len(all_votes)}")

    votes_path = os.path.join(OUT, "uniswap_votes.csv")
    with open(votes_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["block", "tx", "voter", "proposal_id", "support", "votes"])
        w.writeheader()
        w.writerows(all_votes)
    print(f"Saved: {votes_path}")

    print("\nUniswap ProposalCreated events...")
    topic_pc = base.topic(base.EV_PROPOSAL_CREATED)
    props_alpha = base.fetch_logs(w3, GOV_ALPHA_UNI, topic_pc, ALPHA_START_BLOCK_UNI, BRAVO_START_BLOCK_UNI - 1)
    props_bravo = base.fetch_logs(w3, GOV_BRAVO_UNI, topic_pc, BRAVO_START_BLOCK_UNI, latest)
    all_props = [base.parse_proposal_created(l) for l in props_alpha + props_bravo]
    print(f"Total proposals: {len(all_props)}")

    props_path = os.path.join(OUT, "uniswap_proposals.csv")
    with open(props_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["block", "tx", "proposal_id", "proposer"])
        w.writeheader()
        w.writerows(all_props)
    print(f"Saved: {props_path}")

    print("\nDone.")


if __name__ == "__main__":
    main()
