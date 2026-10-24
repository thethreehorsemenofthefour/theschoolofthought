"""Read-only decision audit APIs. Signer secrets are never exposed here."""

import asyncio
import re
from pathlib import Path

from flask import Blueprint, Response, jsonify, request, stream_with_context
from mirofish_audit.read import graph_stream, open_store, read_status
from mirofish_audit.solana import AuditConfig, SolanaClient, verify_event

audit_bp = Blueprint("audit", __name__)


def simulation_directory(simulation_id):
    from ..services.simulation_runner import SimulationRunner

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", simulation_id):
        raise ValueError("Invalid simulation ID")
    directory = Path(SimulationRunner.RUN_STATE_DIR).resolve() / simulation_id
    if not directory.is_dir():
        raise FileNotFoundError("Simulation not found")
    return directory


def selected_run(simulation_id):
    directory = simulation_directory(simulation_id)
    store = open_store(directory)
    run = store.run(request.args.get("run_id")) if store else None
    if not run:
        raise FileNotFoundError("Audit run not found")
    return store, run["run_id"]


@audit_bp.errorhandler(ValueError)
def invalid_request(error):
    return jsonify(success=False, error=str(error)), 400


@audit_bp.errorhandler(FileNotFoundError)
def missing_resource(error):
    return jsonify(success=False, error=str(error)), 404


@audit_bp.get("/<simulation_id>/audit/status")
def audit_status(simulation_id):
    directory = simulation_directory(simulation_id)
    run_id = request.args.get("run_id")
    store = open_store(directory)
    if run_id and (store is None or store.run(run_id) is None):
        raise FileNotFoundError("Audit run not found")
    return jsonify(success=True, data=read_status(directory, run_id))


@audit_bp.get("/<simulation_id>/audit/events")
def audit_events(simulation_id):
    store, run_id = selected_run(simulation_id)
    try:
        cursor = int(request.args.get("cursor", 0))
        limit = int(request.args.get("limit", 100))
        agent_id = int(request.args["agent_id"]) if "agent_id" in request.args else None
        round_num = int(request.args["round"]) if "round" in request.args else None
    except ValueError:
        raise ValueError(
            "cursor, limit, agent_id, and round must be integers"
        ) from None
    if cursor < 0 or not 1 <= limit <= 1000:
        raise ValueError(
            "cursor must be nonnegative and limit must be between 1 and 1000"
        )
    platform = request.args.get("platform")
    if platform is not None and platform not in ("twitter", "reddit", "system"):
        raise ValueError("Invalid platform")
    events = store.events(
        run_id,
        cursor=cursor,
        limit=limit,
        agent_id=agent_id,
        platform=platform,
        round_num=round_num,
    )
    for event in events:
        event["publication_receipts"] = store.receipts(event["event_id"])
    return jsonify(
        success=True,
        data={
            "run_id": run_id,
            "events": events,
            "next_cursor": events[-1]["sequence"] if events else cursor,
        },
    )


@audit_bp.get("/<simulation_id>/audit/graph")
def audit_graph(simulation_id):
    store, run_id = selected_run(simulation_id)
    response = Response(
        stream_with_context(graph_stream(store, run_id)), mimetype="application/json"
    )
    response.headers["Content-Disposition"] = (
        f'attachment; filename="{run_id}-decision-graph.json"'
    )
    return response


@audit_bp.get("/<simulation_id>/audit/events/<event_id>/verify")
def audit_verify(simulation_id, event_id):
    store, run_id = selected_run(simulation_id)
    if not re.fullmatch(r"[a-f0-9]{64}", event_id):
        raise ValueError("Invalid event ID")
    if store.event(run_id, event_id) is None:
        raise FileNotFoundError("Audit event not found")

    async def check():
        client = SolanaClient(AuditConfig.from_env())
        try:
            return await verify_event(store, run_id, event_id, client)
        finally:
            await client.close()

    return jsonify(success=True, data=asyncio.run(check()))
