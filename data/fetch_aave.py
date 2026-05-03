"""
Fetch Aave Governance data from Ethereum mainnet.
Aave uses a custom Governance contract (different from Compound's Bravo).
Event: VoteEmitted(uint256 indexed id, address indexed voter, bool support, uint256 votingPower)
       ProposalCreated(uint256 id, address indexed creator, ...)
"""
import os
import sys
import csv

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_compound as base
from web3 import Web3

OUT = os.path.dirname(os.path.abspath(__file__))

# Aave Governance V2 (active since Dec 2020; replaced Aave Governance V1)
AAVE_GOV_V2 = "0xEC568fffba86c094cf06b22134B23074DFE2252c"
AAVE_V2_START_BLOCK = 11_427_237   # Dec 2020

# Aave V1 (early phase, briefly used)
AAVE_GOV_V1 = "0x8a2Efd9A790199F4c94c6effE210fce0B4724f52"
AAVE_V1_START_BLOCK = 11_088_437   # Oct 2020

# Aave-specific event signatures
EV_VOTE_EMITTED = "VoteEmitted(uint256,address,bool,uint256)"
EV_PROPOSAL_CREATED_AAVE = (
    "ProposalCreated(uint256,address,address,address[],uint256[],string[],bytes[],bool[],uint256,uint256,address,bytes32)"
)


def parse_aave_vote(log):
    """VoteEmitted(uint256 id, address indexed voter, bool support, uint256 votingPower)
    Only voter is indexed. id, support, votingPower are in data."""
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
        "tx": log["transactionHash"].hex() if hasattr(log["transactionHash"], "hex") else log["transactionHash"],
        "voter": voter,
        "proposal_id": proposal_id,
        "support": 1 if support else 0,
        "votes": votes,
    }


def parse_aave_proposal(log):
    """ProposalCreated(uint256 id, address indexed creator, address indexed executor, ...)
    creator (topic1) and executor (topic2) are indexed. id is in data."""
    creator = "0x" + log["topics"][1].hex()[-40:] if len(log["topics"]) > 1 else "0x" + "0" * 40
    data = log["data"]
    if isinstance(data, bytes):
        data = data.hex()
    if data.startswith("0x"):
        data = data[2:]
    proposal_id = int(data[0:64], 16)
    return {
        "block": log["blockNumber"],
        "tx": log["transactionHash"].hex() if hasattr(log["transactionHash"], "hex") else log["transactionHash"],
        "proposal_id": proposal_id,
        "proposer": creator,
    }


def main():
    w3 = Web3(Web3.HTTPProvider(base.RPC, request_kwargs={"timeout": 30}))
    latest = w3.eth.block_number
    print(f"Latest block: {latest:,}\n", flush=True)

    print("Aave V2 VoteEmitted events...", flush=True)
    topic_vc = base.topic(EV_VOTE_EMITTED)
    logs_vc = base.fetch_logs(w3, AAVE_GOV_V2, topic_vc, AAVE_V2_START_BLOCK, latest)
    votes = [parse_aave_vote(l) for l in logs_vc]
    print(f"Total Aave V2 votes: {len(votes)}", flush=True)

    base.save_csv(votes, ["block", "tx", "voter", "proposal_id", "support", "votes"],
                  os.path.join(OUT, "aave_votes.csv"))

    print("\nAave V2 ProposalCreated events...", flush=True)
    topic_pc = base.topic(EV_PROPOSAL_CREATED_AAVE)
    logs_pc = base.fetch_logs(w3, AAVE_GOV_V2, topic_pc, AAVE_V2_START_BLOCK, latest)
    props = [parse_aave_proposal(l) for l in logs_pc]
    print(f"Total Aave V2 proposals: {len(props)}", flush=True)

    base.save_csv(props, ["block", "tx", "proposal_id", "proposer"],
                  os.path.join(OUT, "aave_proposals.csv"))

    print("\nDone.", flush=True)


if __name__ == "__main__":
    main()
