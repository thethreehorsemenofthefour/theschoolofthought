"""Project-local key creation, publication recovery, and live smoke tests."""

import argparse
import asyncio
import json
import os
from pathlib import Path

from solders.keypair import Keypair

from .lease import AuditLease
from .read import graph_stream, open_store
from .runtime import store_path
from .solana import PROJECT_ROOT, AuditConfig, MemoPublisher, SolanaClient, verify_event
from .store import AuditStore


def local_path(value):
    path = Path(value)
    path = (path if path.is_absolute() else PROJECT_ROOT / path).resolve()
    if not path.is_relative_to(PROJECT_ROOT):
        raise ValueError("Created files must stay inside this repository")
    return path


def keygen(path):
    path = local_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    keypair = Keypair()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as output:
        json.dump(list(bytes(keypair)), output)
    return {"public_key": str(keypair.pubkey()), "keypair_path": str(path)}


async def recover(directory, run_id, client):
    directory = local_path(directory)
    store = open_store(directory)
    if store is None or not (run := store.run(run_id)):
        raise ValueError("Audit run not found")
    run_id = run["run_id"]
    with AuditLease(store_path(directory).with_suffix(".producer.lock")):
        publisher = MemoPublisher(store, run_id, client)
        await publisher.check_identity()
        if (
            run["status"] in ("completed", "recovered")
            and not store.status(run_id)["pending_records"]
        ):
            return store.status(run_id)
        with store.connect() as db:
            undecided = [
                json.loads(r[0])
                for r in db.execute(
                    """SELECT d.payload FROM events d
                WHERE d.run_id=? AND d.kind='decision' AND NOT EXISTS
                (SELECT 1 FROM events o WHERE o.run_id=d.run_id AND o.kind IN ('outcome','outcome_unknown')
                 AND json_extract(o.payload,'$.decision_id')=d.event_id)""",
                    (run_id,),
                )
            ]
        for decision in undecided:
            store.append(
                run_id,
                "outcome_unknown",
                platform=decision["platform"],
                round_num=decision["round_num"],
                agent_id=decision["agent_id"],
                entity_uuid=decision.get("entity_uuid"),
                decision_id=decision["event_id"],
                success=None,
                reason="Producer exited before the outcome was durably recorded",
            )
        store.append(
            run_id,
            "recovery_manifest",
            outcome="interrupted",
            unknown_outcomes=len(undecided),
            record_count=store.status(run_id)["records"],
        )
        await publisher.flush()
        store.set_status(run_id, "recovered")
    return store.status(run_id)


async def smoke(directory, client):
    """Synthetic public summaries, explicitly identified as test fixtures."""
    directory = local_path(directory)
    genesis, signer = await client.preflight()
    store = AuditStore(store_path(directory))
    with AuditLease(store.path.with_suffix(".producer.lock")):
        run = store.create_run("audit-smoke", genesis, signer)
        store.append(
            run,
            "run_start",
            simulation_id="audit-smoke",
            summary_source="fixture",
            genesis_hash=genesis,
            signer=signer,
        )
        for agent_id in (0, 1):
            decision = store.append(
                run,
                "decision",
                platform="twitter",
                round_num=1,
                agent_id=agent_id,
                entity_uuid=f"fixture-agent-{agent_id}",
                action="CREATE_POST",
                action_args={"content": "A public test statement 🌍"},
                summary_source="fixture",
                decision_summary="Express support for the proposed lower cost",
                selection_reasons=[
                    "The proposed cost meets the fixture's stated priority"
                ],
                salient_observations=["This is a synthetic integration test; 支持"],
            )
            store.append(
                run,
                "outcome",
                platform="twitter",
                round_num=1,
                agent_id=agent_id,
                decision_id=decision["event_id"],
                success=True,
                result={"post_id": agent_id},
            )
        store.append(
            run, "round_manifest", platform="twitter", round_num=1, participants=[0, 1]
        )
        store.append(
            run,
            "run_manifest",
            outcome="completed",
            record_count=store.status(run)["records"],
        )
        await MemoPublisher(store, run, client).flush()
        checks = [
            await verify_event(store, run, event["event_id"], client)
            for event in store.iterate(run)
        ]
        if not all(check["status"] == "verified" for check in checks):
            raise RuntimeError(
                "Live smoke records were published but independent verification did not complete"
            )
        store.set_status(run, "completed")
    return dict(
        store.status(run),
        verification="verified",
        signatures=sorted({sig for c in checks for sig in c["signatures"]}),
    )


async def network_command(args):
    config = AuditConfig.from_env()
    client = SolanaClient(config)
    try:
        if args.command == "airdrop":
            signature = await client.rpc(
                "requestAirdrop", [str(client.keypair.pubkey()), 1_000_000_000]
            )
            while True:
                status = (
                    await client.rpc(
                        "getSignatureStatuses",
                        [[signature], {"searchTransactionHistory": True}],
                    )
                )["value"][0]
                if status and status.get("confirmationStatus") == "finalized":
                    if status.get("err") is not None:
                        raise RuntimeError("Local faucet transaction failed")
                    break
                await asyncio.sleep(config.poll_seconds)
            return {
                "signature": signature,
                "status": "finalized",
                "public_key": str(client.keypair.pubkey()),
            }
        if args.command == "check":
            genesis, signer = await client.preflight()
            return {
                "genesis_hash": genesis,
                "public_key": signer,
                "commitment": "finalized",
            }
        if args.command == "recover":
            return await recover(args.simulation_dir, args.run_id, client)
        return await smoke(args.simulation_dir, client)
    finally:
        await client.close()


def main():
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    keys = sub.add_parser("keygen")
    keys.add_argument("--path", default=".local/solana/payer.json")
    for name in ("check", "airdrop", "recover", "smoke", "export"):
        command = sub.add_parser(name)
        if name in ("recover", "smoke", "export"):
            command.add_argument("simulation_dir")
        if name in ("recover", "export"):
            command.add_argument("--run-id")
        if name != "export":
            command.add_argument("--timeout", type=float, default=180)
    args = parser.parse_args()
    try:
        if args.command == "keygen":
            result = keygen(args.path)
        elif args.command == "export":
            store = open_store(local_path(args.simulation_dir))
            run = store.run(args.run_id) if store else None
            if not run:
                raise ValueError("Audit run not found")
            for chunk in graph_stream(store, run["run_id"]):
                print(chunk, end="")
            print()
            return
        else:

            async def bounded():
                return await asyncio.wait_for(
                    network_command(args), timeout=args.timeout
                )

            result = asyncio.run(bounded())
        print(json.dumps(result, indent=2))
    except (TimeoutError, ValueError, RuntimeError, OSError) as exc:
        parser.exit(1, f"Audit command failed: {str(exc) or type(exc).__name__}\n")


if __name__ == "__main__":
    main()
