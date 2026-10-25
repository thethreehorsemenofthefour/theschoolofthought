"""Flask blueprint for the audit chain dashboard: GET /api/audit/... plus POST verify."""

import asyncio
import json

from flask import Blueprint, jsonify, request

from . import dashboard
from .solana import AuditConfig, RpcError, SolanaClient, verify_event, verify_record


def create_audit_blueprint(data_dir) -> Blueprint:
    # "audit" is taken by app/api/audit.py (mounted under /api/simulation).
    bp = Blueprint("audit_chain", __name__)

    def ok(data):
        return jsonify({"success": True, "data": data})

    def fail(message, code):
        return jsonify({"success": False, "error": message}), code

    def run_id_from(store, body=None):
        run_id = request.args.get("run_id") or (body or {}).get("run_id")
        return dashboard.resolve_run(store, run_id)

    @bp.errorhandler(LookupError)
    def not_found(exc):
        return fail(str(exc), 404)

    @bp.get("/simulations")
    def simulations():
        return ok(dashboard.list_simulations(data_dir))

    @bp.get("/<simulation_id>/runs")
    def runs(simulation_id):
        store = dashboard.open_store(data_dir, simulation_id)
        return ok([store.status(r["run_id"]) for r in store.runs()])

    @bp.get("/<simulation_id>/chain")
    def chain(simulation_id):
        store = dashboard.open_store(data_dir, simulation_id)
        return ok(dashboard.chain_view(store, run_id_from(store)))

    @bp.get("/<simulation_id>/blocks/<batch_id>")
    def block(simulation_id, batch_id):
        store = dashboard.open_store(data_dir, simulation_id)
        return ok(dashboard.block_view(store, run_id_from(store), batch_id))

    @bp.get("/<simulation_id>/events/<event_id>")
    def event(simulation_id, event_id):
        store = dashboard.open_store(data_dir, simulation_id)
        return ok(dashboard.event_view(store, run_id_from(store), event_id))

    @bp.get("/<simulation_id>/chain/full")
    def chain_full(simulation_id):
        store = dashboard.open_store(data_dir, simulation_id)
        return ok(dashboard.chain_full_view(store, run_id_from(store)))

    @bp.get("/<simulation_id>/decisions")
    def decisions(simulation_id):
        store = dashboard.open_store(data_dir, simulation_id)
        return ok(dashboard.decisions_view(store, run_id_from(store)))

    @bp.get("/<simulation_id>/graph")
    def graph(simulation_id):
        store = dashboard.open_store(data_dir, simulation_id)
        return ok(dashboard.graph_view(store, run_id_from(store)))

    @bp.get("/<simulation_id>/reasoning-check")
    def reasoning_check(simulation_id):
        """Results of experiments/cot_vs_interp for this simulation: CoT reading vs. activations."""
        if not dashboard.SAFE_ID.match(simulation_id or ""):
            return fail("Unknown simulation", 404)
        for root in dashboard._roots(data_dir):
            path = root / simulation_id / "reasoning_check.json"
            if path.exists():
                return ok(json.loads(path.read_text(encoding="utf-8")))
        return fail("No reasoning check for this simulation yet", 404)

    @bp.get("/<simulation_id>/tx/<signature>")
    def transaction(simulation_id, signature):
        """One anchoring transaction, read from the configured validator.

        The public Solana Explorer cannot read a local validator from the browser, so
        MiroFish fetches it here and says which block of this simulation it anchors.
        """
        if not dashboard.SIGNATURE.fullmatch(signature):
            return fail("Not a Solana transaction signature", 400)
        store = dashboard.open_store(data_dir, simulation_id)
        try:
            client = SolanaClient(AuditConfig.from_env())
        except ValueError as exc:
            return fail(str(exc), 400)

        async def fetch():
            answers = {}
            try:
                answers["genesis"] = await client.rpc("getGenesisHash")
                answers["tx"] = await client.rpc("getTransaction", [signature, {
                    "encoding": "jsonParsed", "commitment": "confirmed", "maxSupportedTransactionVersion": 0}])
                statuses = await client.rpc("getSignatureStatuses", [[signature], {"searchTransactionHistory": True}])
                answers["status"] = (statuses or {}).get("value", [None])[0]
            except RpcError as exc:
                answers["error"] = str(exc)
            finally:
                await client.close()
            return answers

        return ok(dashboard.transaction_view(store, signature, asyncio.run(fetch()), client.config.rpc_url))

    @bp.post("/<simulation_id>/verify")
    def verify(simulation_id):
        """Body: {"run_id"?, "event_id"} to check a stored record, or {"run_id"?, "record"} for a pasted one."""
        body = request.get_json(silent=True) or {}
        store = dashboard.open_store(data_dir, simulation_id)
        run_id = run_id_from(store, body)
        try:
            client = SolanaClient(AuditConfig.from_env())
        except ValueError as exc:
            return fail(str(exc), 400)

        async def check():
            try:
                if "record" in body:
                    return await verify_record(store, run_id, body["record"], client)
                if isinstance(body.get("event_id"), str):
                    return await verify_event(store, run_id, body["event_id"], client)
                return {"status": "mismatch", "reason": "Send an event_id or a record"}
            finally:
                await client.close()

        return ok(asyncio.run(check()))

    return bp
