"""Seed a demo audit trail so the chain dashboard has something to show.

    python scripts/seed_audit_demo.py                 # local only: blocks stay unpublished
    python scripts/seed_audit_demo.py --publish       # anchor each round on Solana (needs a funded
                                                      # keypair, see SOLANA_KEYPAIR_PATH)

It writes uploads/simulations/<id>/audit/audit.sqlite3 with a prop-AMM market-entry
scenario: a question, assumptions A1-A8, a data snapshot, a few rounds of agent
decisions and outcomes, annotations, and round manifests. One Merkle batch is
built per round. The content is scripted sample data, not model output.
"""

import argparse
import asyncio
import os
import random
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from mirofish_audit.records import digest  # noqa: E402
from mirofish_audit.runtime import store_path  # noqa: E402
from mirofish_audit.store import AuditStore  # noqa: E402

DATA_DIR = BACKEND / "uploads" / "simulations"

QUESTION = ("Should our desk launch an on-chain market-making operation (a prop AMM) for SOL-USDC "
            "on Solana, keep quoting SOL on Coinbase only, or wait a quarter?")
ASSUMPTIONS = [
    ("A1", "On-chain SOL-USDC volume stays near today's level."),
    ("A2", "Incumbent prop AMMs don't cut fees in response."),
    ("A3", "Jupiter keeps routing to whichever venue quotes best."),
    ("A4", "Our quote updates land fast enough to avoid being picked off by arbitrageurs."),
    ("A5", "Coinbase stays the reference price."),
    ("A6", "No UK or EU rule change for on-chain market making during the window."),
    ("A7", "SOL volatility stays near current levels."),
    ("A8", "We can put enough inventory on-chain."),
]
AGENTS = [
    (0, "Desk PM", 0.5), (1, "Quant researcher", 0.3), (2, "Risk officer", -0.3),
    (3, "Incumbent prop AMM A", -0.7), (4, "Incumbent prop AMM B", -0.5),
    (5, "CEX-DEX arbitrageur", 0.2), (6, "Whale trader", 0.4), (7, "Compliance (UK)", -0.1),
    (8, "Router analyst", 0.1), (9, "Crypto-Twitter commentator", 0.6),
]
LINES = {
    0: [("Our edge is quote speed; a SOL-USDC prop AMM puts it where most flow already is.", ["A1", "A3"]),
        ("If rivals hold fees, we take share within weeks.", ["A2"])],
    1: [("Backtests show our quotes would have won about a third of $10k routes.", ["A3", "A4"]),
        ("Volatility is the swing factor for inventory risk.", ["A7"])],
    2: [("Inventory on-chain is hard to hedge quickly in a selloff.", ["A8", "A7"]),
        ("Being picked off by arbitrageurs is the main loss path.", ["A4"])],
    3: [("We will match any fee cut to defend SOL-USDC flow.", ["A2"]),
        ("A new entrant splits flow but routing still favours the tightest quote.", ["A3"])],
    4: [("We can widen less than a newcomer; our costs are already sunk.", ["A2"]),
        ("Expect a short fee war, then consolidation.", ["A2", "A1"])],
    5: [("A new venue with slower updates is free money for us at first.", ["A4"]),
        ("Coinbase still sets the price; on-chain follows.", ["A5"])],
    6: [("Tighter on-chain quotes mean less slippage on big orders.", ["A1"]),
        ("I route wherever Jupiter finds the best fill.", ["A3"])],
    7: [("No new UK rules expected this quarter, but disclosures matter.", ["A6"]),
        ("Keep records of every quoting decision; regulators will ask.", ["A6"])],
    8: [("Routing share flips quickly when a venue quotes 1bp better.", ["A3"]),
        ("Last January showed a newcomer can overtake an incumbent.", ["A3", "A1"])],
    9: [("A big desk entering on-chain is bullish for Solana DeFi.", ["A1"]),
        ("Fee wars are great for traders, bad for margins.", ["A2"])],
}
ACTIONS = ["CREATE_POST", "QUOTE_POST", "CREATE_COMMENT", "LIKE_POST", "REPOST"]


def seed(simulation_id: str, rounds: int, seed_value: int) -> tuple[AuditStore, str, list[int]]:
    rng = random.Random(seed_value)
    path = store_path(DATA_DIR / simulation_id)
    if path.exists():
        raise SystemExit(f"{path} already exists; pick another --simulation-id")
    store = AuditStore(path)
    run = store.create_run(simulation_id, "unpublished-demo", "none")
    store.append(run, "run_start", simulation_id=simulation_id, genesis_hash="unpublished-demo", signer="none",
                 platforms=["twitter"], agents=[{"agent_id": a, "entity_uuid": None, "name": n} for a, n, _ in AGENTS])
    store.append(run, "question", text=QUESTION)
    for aid, text in ASSUMPTIONS:
        store.append(run, "assumption", assumption_id=aid, text=text)
    store.append(run, "data_snapshot", item={"id": "sat-2200", "source": "demo",
                                             "jupiter_price_impact_bps": {"10000": 1.8, "100000": 5.6},
                                             "coinbase_spread_bps": 1.1, "note": "Illustrative numbers"})
    store.append(run, "forecast", item={"id": "F1", "text": "Sun 10:00: $100k SOL->USDC on Jupiter costs 4-7 bps",
                                        "low": 4, "high": 7, "unit": "bps"})
    store.prepare_batch(run, mode="merkle")
    batch_ends = [store.status(run)["records"]]
    posts, next_post = [], 1
    for number in range(1, rounds + 1):
        active = rng.sample(AGENTS, k=rng.randint(6, len(AGENTS)))
        for agent_id, name, bias in active:
            text, tags = rng.choice(LINES[agent_id])
            action = "CREATE_POST" if not posts else rng.choice(ACTIONS)
            target = rng.choice(posts) if posts and action != "CREATE_POST" else None
            args = {"content": text} if action in ("CREATE_POST", "CREATE_COMMENT") else {}
            if action == "QUOTE_POST":
                args = {"post_id": target, "quote_content": text}
            elif target is not None:
                args["post_id"] = target
            refs = [{"platform": "twitter", "kind": "post", "id": str(target), "relation": action.lower()}] if target else []
            reasoning = None
            if rng.random() < 0.6:
                raw = f"{name} weighing the entry: {text} Considering {', '.join(tags)}."
                reasoning = {"reasoning_sha256": store.save_reasoning(run, raw, "reasoning_content"),
                             "reasoning_source": "reasoning_content", "reasoning_chars": len(raw)}
            decision = store.append(run, "decision", platform="twitter", round_num=number, agent_id=agent_id,
                                    action=action, action_args=args, summary_source="model",
                                    source_references=refs, decision_summary=text,
                                    selection_reasons=[f"Fits my view as {name.lower()}"],
                                    salient_observations=[f"Round {number} discussion"], **(reasoning or {}))
            result = {"success": True}
            if action in ("CREATE_POST", "QUOTE_POST", "REPOST"):
                result["post_id"] = next_post
                posts.append(next_post)
                next_post += 1
            store.append(run, "outcome", platform="twitter", round_num=number, agent_id=agent_id,
                         decision_id=decision["event_id"], action=action, success=True, result=result)
            stance = max(-1.0, min(1.0, round(bias + rng.uniform(-0.25, 0.25), 2)))
            store.append(run, "annotation", platform="twitter", round_num=number,
                         decision_id=decision["event_id"], subject_agent_id=agent_id, annotator_model="demo",
                         basis="exposed_reasoning" if reasoning else "stated_summary",
                         reasoning_sha256=(reasoning or {}).get("reasoning_sha256"),
                         main_points=[text], stance=stance, assumptions=sorted(tags))
        ids = [r["event_id"] for r in store.events(run, platform="twitter", round_num=number, limit=100000)]
        store.append(run, "round_manifest", platform="twitter", round_num=number,
                     participants=sorted(a for a, _, _ in active), record_count=len(ids), records_digest=digest(ids))
        store.prepare_batch(run, mode="merkle")
    store.set_status(run, "completed")
    return store, run, batch_ends


async def publish(store: AuditStore, run: str):
    from mirofish_audit.solana import AuditConfig, MemoPublisher, SolanaClient
    client = SolanaClient(AuditConfig.from_env())
    try:
        genesis, signer = await client.preflight()
        with store.connect() as db:
            db.execute("UPDATE runs SET genesis_hash=?, signer=? WHERE run_id=?", (genesis, signer, run))
        await MemoPublisher(store, run, client).flush()
        store.set_status(run, "completed")  # flush leaves the run marked "running"
    finally:
        await client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--simulation-id", default="demo-prop-amm")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--publish", action="store_true", help="anchor the blocks on Solana")
    args = parser.parse_args()
    store, run, _ = seed(args.simulation_id, args.rounds, args.seed)
    if args.publish:
        os.environ.setdefault("SOLANA_COMMITMENT", "finalized")
        asyncio.run(publish(store, run))
    status = store.status(run)
    print(f"Seeded {status['records']} records in {len(store.batches(run))} blocks at {store.path}")
    print("Published to Solana" if args.publish else "Blocks are unpublished (run with --publish to anchor them)")


if __name__ == "__main__":
    main()
