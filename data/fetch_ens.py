"""
Fetch ENS Governance data from Ethereum mainnet.
ENS uses the standard OpenZeppelin Governor which emits the same
VoteCast event as Compound's Bravo.
"""
import os
import sys
import csv

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_compound as base
from web3 import Web3

OUT = os.path.dirname(os.path.abspath(__file__))

# ENS Governor (OpenZeppelin GovernorTimelockControl)
ENS_GOVERNOR = "0x323A76393544d5ecca80cd6ef2A560C6a395b7E3"
ENS_START_BLOCK = 13_533_418  # Nov 2021


def main():
    w3 = Web3(Web3.HTTPProvider(base.RPC, request_kwargs={"timeout": 30}))
    latest = w3.eth.block_number
    print(f"Latest block: {latest:,}\n", flush=True)

    print("ENS VoteCast events...", flush=True)
    topic_vc = base.topic(base.EV_VOTE_CAST_BRAVO)
    logs_vc = base.fetch_logs(w3, ENS_GOVERNOR, topic_vc, ENS_START_BLOCK, latest)
    votes = [base.parse_vote_cast_bravo(l) for l in logs_vc]
    print(f"Total ENS votes: {len(votes)}", flush=True)

    base.save_csv(votes, ["block", "tx", "voter", "proposal_id", "support", "votes"],
                  os.path.join(OUT, "ens_votes.csv"))

    print("\nENS ProposalCreated events...", flush=True)
    topic_pc = base.topic(base.EV_PROPOSAL_CREATED)
    logs_pc = base.fetch_logs(w3, ENS_GOVERNOR, topic_pc, ENS_START_BLOCK, latest)
    props = [base.parse_proposal_created(l) for l in logs_pc]
    print(f"Total ENS proposals: {len(props)}", flush=True)

    base.save_csv(props, ["block", "tx", "proposal_id", "proposer"],
                  os.path.join(OUT, "ens_proposals.csv"))

    print("\nDone.", flush=True)


if __name__ == "__main__":
    main()
