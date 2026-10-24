"""Local-only browser test suite for swarm decisions and Solana audit records."""

import argparse
import asyncio
import copy
import ipaddress
import json
import os
import re
import sqlite3
import threading
import uuid
from pathlib import Path
from urllib.parse import urlparse

from dotenv import dotenv_values
from flask import Flask, Response, jsonify, request, stream_with_context
from werkzeug.exceptions import HTTPException

from .model_config import (
    GEMINI_BASE_URL,
    discover_models,
    loopback_url,
    provider_connection,
    resolve_models,
)
from .read import graph_stream
from .records import canonical, utc_now
from .solana import PROJECT_ROOT, AuditConfig, SolanaClient, verify_event
from .store import AuditStore

ACTIVE_STATES = {
    "queued",
    "preparing",
    "planning",
    "running",
    "waiting_for_finality",
    "synthesizing",
    "stopping",
}


def write_private(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as output:
            json.dump(value, output, ensure_ascii=False)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class Settings:
    def __init__(self, workspace, data_dir):
        self.workspace, self.path = workspace, data_dir / "settings.json"
        self.lock = threading.RLock()

    def read(self):
        with self.lock:
            environment = {**dotenv_values(self.workspace / ".env"), **os.environ}
            base_url = environment.get("LLM_BASE_URL") or GEMINI_BASE_URL
            provider = (
                "local"
                if loopback_url(base_url)
                else "gemini"
                if "generativelanguage.googleapis.com" in base_url
                else "openai-compatible"
            )
            values = {
                "provider": provider,
                "llm_base_url": base_url,
                "orchestrator_model": environment.get("ORCHESTRATOR_MODEL_NAME")
                or environment.get("LLM_MODEL_NAME")
                or "",
                "swarm_model": environment.get("SWARM_MODEL_NAME")
                or environment.get("LLM_MODEL_NAME")
                or "",
                "llm_api_key": environment.get("LLM_API_KEY") or "",
            }
            if self.path.exists():
                try:
                    saved = json.loads(self.path.read_text())
                except (OSError, ValueError) as exc:
                    raise ValueError(
                        "Saved settings cannot be read; repair the local settings file"
                    ) from exc
                if not isinstance(saved, dict):
                    raise ValueError("Saved settings must be an object")
                values.update({key: saved[key] for key in values if key in saved})
                for role in ("orchestrator_model", "swarm_model"):
                    if role not in saved and saved.get("llm_model"):
                        values[role] = saved["llm_model"]
            return values

    @staticmethod
    def public(values):
        return {
            **{key: value for key, value in values.items() if key != "llm_api_key"},
            "llm_api_key_set": bool(values.get("llm_api_key")),
        }

    def save(self, body):
        with self.lock:
            allowed = {
                "provider",
                "llm_base_url",
                "orchestrator_model",
                "swarm_model",
                "llm_api_key",
                "clear_llm_api_key",
            }
            if set(body) - allowed:
                raise ValueError(
                    "Unsupported settings: " + ", ".join(sorted(set(body) - allowed))
                )
            previous = self.read()
            values = dict(previous)
            for key in (
                "provider",
                "llm_base_url",
                "orchestrator_model",
                "swarm_model",
            ):
                if key in body:
                    if not isinstance(body[key], str) or len(body[key]) > 2048:
                        raise ValueError(
                            f"{key} must be text of at most 2048 characters"
                        )
                    values[key] = body[key].strip()
            supplied_key = body.get("llm_api_key", "")
            if not isinstance(supplied_key, str) or len(supplied_key) > 8192:
                raise ValueError("The API key must be text of at most 8192 characters")
            scope_changed = any(
                values[key] != previous[key] for key in ("provider", "llm_base_url")
            )
            values["llm_api_key"] = supplied_key.strip() or (
                "" if scope_changed else previous["llm_api_key"]
            )
            if scope_changed:
                for role in ("orchestrator_model", "swarm_model"):
                    if role not in body:
                        values[role] = ""
            if body.get("clear_llm_api_key") is True:
                values["llm_api_key"] = ""
            # Saving an empty key is allowed; starting a remote run requires one.
            provider_connection(
                {**values, "llm_api_key": values["llm_api_key"] or "validation-only"}
            )
            write_private(self.path, values)
            return self.public(values)

    def solana_config(self, values=None):
        return AuditConfig(keypair_path=self.workspace / ".local/solana/payer.json")


def context_title(context):
    if isinstance(context, dict):
        for key in ("title", "task", "question"):
            if isinstance(context.get(key), str) and context[key].strip():
                context = context[key]
                break
    text = (
        context if isinstance(context, str) else json.dumps(context, ensure_ascii=False)
    )
    return text[:100] + ("…" if len(text) > 100 else "")


def validate_options(body, settings):
    if set(body) - {"context", "rounds"}:
        raise ValueError(
            "Provide context; members and steps are created by the orchestrator"
        )
    context = body.get("context", {})
    canonical(context)
    options = {"context": context}
    if "rounds" in body:
        rounds = body["rounds"]
        if isinstance(rounds, bool) or not isinstance(rounds, int) or rounds < 1:
            raise ValueError("Steps must be a positive integer")
        options["rounds"] = rounds
    provider_connection(settings)
    return options


class BusyError(RuntimeError):
    pass


class Jobs:
    def __init__(self, data_dir, settings, engine=None):
        self.directory, self.settings, self.engine = data_dir, settings, engine
        self.lock, self.jobs, self.stops = threading.RLock(), {}, {}
        for path in (data_dir / "jobs").glob("*.json"):
            try:
                job = json.loads(path.read_text())
                if job.get("mode") == "demo":
                    continue
                if job["status"] in ACTIVE_STATES:
                    job.update(
                        status="interrupted",
                        message="Server restarted; retained audit records remain available",
                    )
                self.jobs[job["id"]] = job
            except (ValueError, OSError, KeyError, TypeError):
                continue

    def get(self, job_id):
        with self.lock:
            if job_id not in self.jobs:
                raise FileNotFoundError("Job not found")
            return copy.deepcopy(self.jobs[job_id])

    def all(self):
        with self.lock:
            return sorted(
                copy.deepcopy(list(self.jobs.values())),
                key=lambda job: job["created_at"],
                reverse=True,
            )

    def update(self, job_id, values):
        with self.lock:
            self.jobs[job_id].update(values, updated_at=utc_now())
            write_private(self.directory / "jobs" / f"{job_id}.json", self.jobs[job_id])

    def start(self, body):
        settings = self.settings.read()
        options = validate_options(body, settings)
        self.settings.solana_config(settings)
        with self.lock:
            if any(job["status"] in ACTIVE_STATES for job in self.jobs.values()):
                raise BusyError(
                    "A test is already running; wait for it or stop it first"
                )
            identity = str(uuid.uuid4())
            directory = self.directory / "runs" / f"test-{identity}"
            directory.mkdir(parents=True)
            stop = threading.Event()
            self.stops[identity] = stop
            self.jobs[identity] = {
                "id": identity,
                "status": "queued",
                "round": 0,
                "total_rounds": options.get("rounds"),
                "created_at": utc_now(),
                "topic": context_title(options["context"]),
                "simulation_id": directory.name,
                "message": "Preparing local Solana",
            }
            self.update(identity, {})
            threading.Thread(
                target=self._work,
                args=(identity, directory, options, settings, stop),
                name=f"audit-test-{identity[:8]}",
                daemon=True,
            ).start()
            return self.get(identity)

    def _work(self, identity, directory, options, settings, stop):
        try:
            engine = self.engine
            if engine is None:
                from .testing_runs import run_test

                engine = run_test

            def progress(values):
                allowed = {
                    key: values[key]
                    for key in (
                        "status",
                        "round",
                        "total_rounds",
                        "run_id",
                        "message",
                        "model_calls",
                        "member_count",
                        "orchestrator_model",
                        "swarm_model",
                    )
                    if key in values
                }
                self.update(identity, allowed)

            async def execute():
                from .local_model import ensure_local_model
                from .local_solana import ensure_local_solana
                from .testing_runs import _interruptible

                cancelled = asyncio.Event()

                async def watch_stop():
                    while not stop.is_set():
                        await asyncio.sleep(0.1)
                    cancelled.set()

                watcher = asyncio.create_task(watch_stop())
                try:
                    self.update(identity, {"status": "preparing"})
                    config = await ensure_local_solana(
                        workspace=self.settings.workspace, stop=stop
                    )
                    await ensure_local_model(
                        settings, workspace=self.settings.workspace, stop=stop
                    )
                    resolved = await _interruptible(resolve_models(settings), cancelled)
                    self.update(
                        identity,
                        {
                            key: resolved[key]
                            for key in ("orchestrator_model", "swarm_model")
                        },
                    )
                    resolved.update(
                        solana_rpc_url=config.rpc_url,
                        solana_keypair_path=str(config.keypair_path),
                        expected_genesis_hash=config.expected_genesis_hash,
                    )
                    return await engine(directory, options, resolved, progress, stop)
                finally:
                    watcher.cancel()
                    await asyncio.gather(watcher, return_exceptions=True)

            result = asyncio.run(execute())
            self.update(
                identity,
                {
                    **{
                        key: result[key]
                        for key in ("run_id", "model_calls", "simulation_id")
                        if key in result
                    },
                    "status": result.get("status", "completed"),
                    "message": "Test finished",
                },
            )
        except asyncio.CancelledError:
            self.update(
                identity,
                {
                    "status": "stopped",
                    "message": "Stopped; retained records remain available",
                },
            )
        except Exception as exc:  # noqa: BLE001 -- persist all worker failures instead of abandoning a running job
            error = str(exc) or type(exc).__name__
            if settings.get("llm_api_key"):
                error = error.replace(settings["llm_api_key"], "[redacted]")
            self.update(
                identity,
                {
                    "status": "failed",
                    "error": error[:1500],
                    "message": "Test failed; inspect retained audit records",
                },
            )
        finally:
            with self.lock:
                self.stops.pop(identity, None)

    def stop(self, identity):
        with self.lock:
            job = self.get(identity)
            if job["status"] in ACTIVE_STATES and identity in self.stops:
                self.stops[identity].set()
                self.update(
                    identity,
                    {
                        "status": "stopping",
                        "message": "Stopping after current request; preserving the audit outbox",
                    },
                )
            return self.get(identity)


class Catalog:
    def __init__(self, roots):
        self.roots = roots

    def entries(self):
        found = []
        for root in self.roots:
            for path in root.glob("*/audit/audit.sqlite3"):
                if not path.resolve().is_relative_to(root.resolve()):
                    continue
                store = AuditStore(path)
                try:
                    with store.connect() as db:
                        rows = [
                            dict(row)
                            for row in db.execute(
                                "SELECT * FROM runs ORDER BY created_at DESC"
                            )
                        ]
                        for run in rows:
                            start = db.execute(
                                "SELECT payload FROM events WHERE run_id=? AND kind='run_start' ORDER BY sequence LIMIT 1",
                                (run["run_id"],),
                            ).fetchone()
                            if start and json.loads(start[0]).get("mode") == "demo":
                                continue
                            found.append((path.parent.parent, run))
                finally:
                    store.close()
        return sorted(found, key=lambda item: item[1]["created_at"], reverse=True)

    def find(self, run_id):
        for directory, run in self.entries():
            if run["run_id"] == run_id:
                return directory, run
        raise FileNotFoundError("Audit run not found")


def metadata(directory):
    for name in ("scenario.json", "simulation_config.json"):
        path = directory / name
        if path.exists() and path.stat().st_size <= 2 * 1024 * 1024:
            try:
                value = json.loads(path.read_text())
                if isinstance(value, dict):
                    return value
            except (OSError, ValueError):
                continue
    return {}


def member_details(store, run_id, info):
    with store.connect() as db:
        start_row = db.execute(
            "SELECT payload FROM events WHERE run_id=? AND kind='run_start' ORDER BY sequence LIMIT 1",
            (run_id,),
        ).fetchone()
        start = json.loads(start_row[0]) if start_row else {}
        spawns = [
            json.loads(row[0])
            for row in db.execute(
                "SELECT payload FROM events WHERE run_id=? AND kind='swarm_spawn' ORDER BY sequence",
                (run_id,),
            )
        ]
        rows = db.execute(
            """SELECT platform,agent_id,SUM(kind='decision') AS decision_count,
            SUM(kind IN ('outcome','outcome_unknown','swarm_spawn')) AS outcome_count,
            SUM(kind='outcome_unknown') AS unknown_outcome_count,
            SUM(json_extract(payload,'$.success')=0) AS failure_count,
            MAX(json_extract(payload,'$.entity_uuid')) AS entity_uuid
            FROM events WHERE run_id=? AND agent_id IS NOT NULL GROUP BY platform,agent_id""",
            (run_id,),
        ).fetchall()
    declared, sources = {}, {}
    for declaration in [start, *spawns]:
        for index, entry in enumerate(declaration.get("agents", [])):
            if isinstance(entry, dict):
                actor_id = entry.get("agent_id", index)
                declared[actor_id] = entry
                sources[actor_id] = (
                    "swarm_spawn"
                    if declaration.get("kind") == "swarm_spawn"
                    else "run_start"
                )
    configured = {
        entry.get("agent_id", index): entry
        for index, entry in enumerate(
            info.get("members", info.get("agent_configs", []))
        )
        if isinstance(entry, dict)
    }
    result = {}
    for row in rows:
        item = dict(row)
        actor = declared.get(row["agent_id"], {})
        fallback = configured.get(row["agent_id"], {})
        item.update(
            name=actor.get("name")
            or actor.get("entity_name")
            or fallback.get("name")
            or fallback.get("entity_name")
            or f"Agent {row['agent_id']}",
            persona=actor["persona"]
            if "persona" in actor
            else fallback.get("persona", ""),
            context=actor["context"] if "context" in actor else fallback.get("context"),
            role=actor.get("role", "member"),
            persona_source=sources.get(row["agent_id"], "run_start")
            if "persona" in actor
            else "current_configuration"
            if "persona" in fallback
            else "unavailable",
            entity_uuid=item.get("entity_uuid")
            or actor.get("entity_uuid")
            or fallback.get("entity_uuid"),
        )
        result[row["platform"], row["agent_id"]] = item
    for platform in start.get(
        "platforms", [start.get("platform", info.get("platform", "swarm"))]
    ):
        for actor_id, actor in declared.items():
            result.setdefault(
                (platform, actor_id),
                {
                    "agent_id": actor_id,
                    "platform": platform,
                    "name": actor.get("name") or f"Agent {actor_id}",
                    "persona": actor.get("persona", ""),
                    "context": actor.get("context"),
                    "role": actor.get("role", "member"),
                    "persona_source": sources[actor_id]
                    if "persona" in actor
                    else "unavailable",
                    "entity_uuid": actor.get("entity_uuid"),
                    "decision_count": 0,
                    "outcome_count": 0,
                    "unknown_outcome_count": 0,
                    "failure_count": 0,
                },
            )
    return sorted(
        result.values(), key=lambda item: (item["platform"], item["agent_id"])
    )


def run_summary(directory, run, store=None, *, include_context=False):
    own_store = store is None
    store = store or AuditStore(directory / "audit/audit.sqlite3")
    try:
        data = store.status(run["run_id"])
        with store.connect() as db:
            member_count = db.execute(
                "SELECT COUNT(DISTINCT platform || ':' || agent_id) FROM events WHERE run_id=? AND agent_id >= 0",
                (run["run_id"],),
            ).fetchone()[0]
            start_row = db.execute(
                "SELECT payload FROM events WHERE run_id=? AND kind='run_start' ORDER BY sequence LIMIT 1",
                (run["run_id"],),
            ).fetchone()
            spawn_row = db.execute(
                "SELECT payload FROM events WHERE run_id=? AND kind='swarm_spawn' ORDER BY sequence DESC LIMIT 1",
                (run["run_id"],),
            ).fetchone()
            final_row = (
                db.execute(
                    "SELECT payload FROM events WHERE run_id=? AND kind='decision' AND agent_id=-1 AND json_extract(payload,'$.action')='SYNTHESIZE' ORDER BY sequence DESC LIMIT 1",
                    (run["run_id"],),
                ).fetchone()
                if include_context
                else None
            )
        recorded = json.loads(start_row[0]) if start_row else {}
        spawn = json.loads(spawn_row[0]) if spawn_row else {}
        info = (
            metadata(directory)
            if "context" not in recorded or "mode" not in recorded
            else {}
        )
        context = (
            recorded["context"]
            if "context" in recorded
            else info.get(
                "context",
                info.get(
                    "topic", info.get("simulation_requirement", run["simulation_id"])
                ),
            )
        )
        result = dict(
            data,
            topic=context_title(context),
            mode=recorded.get("mode", info.get("mode", "imported")),
            member_count=len(spawn["agents"]) if "agents" in spawn else member_count,
            total_rounds=spawn.get("total_rounds", recorded.get("total_rounds")),
            orchestrator_model=recorded.get("orchestrator_model"),
            swarm_model=recorded.get("swarm_model"),
        )
        if include_context:
            result["context"] = context
            if final_row:
                final = json.loads(final_row[0])
                if "output" in final:
                    result["final_output"] = final["output"]
                    result["final_decision_id"] = final["event_id"]
        return result
    finally:
        if own_store:
            store.close()


def create_app(*, workspace=PROJECT_ROOT, data_dir=None, run_roots=None, engine=None):
    workspace = Path(workspace).resolve()
    data_dir = Path(data_dir or workspace / ".local/test-app").resolve()
    if not data_dir.is_relative_to(workspace):
        raise ValueError("Testing app data must stay in the repository")
    settings = Settings(workspace, data_dir)
    jobs = Jobs(data_dir, settings, engine)
    catalog = Catalog(
        run_roots or [workspace / "backend/uploads/simulations", data_dir / "runs"]
    )
    app = Flask(
        __name__,
        static_folder=str(Path(__file__).parent / "test_ui"),
        static_url_path="/static",
    )
    app.config.update(MAX_CONTENT_LENGTH=8 * 1024 * 1024, TESTING=False)
    app.extensions.update(
        audit_settings=settings, audit_jobs=jobs, audit_catalog=catalog
    )

    @app.before_request
    def local_requests_only():
        host = urlparse(f"http://{request.host}").hostname
        try:
            local = host == "localhost" or ipaddress.ip_address(host).is_loopback
        except ValueError:
            local = False
        if not local:
            return jsonify(error="This testing app accepts loopback hosts only"), 403
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            if request.headers.get("Origin") and request.headers["Origin"].rstrip(
                "/"
            ) != request.host_url.rstrip("/"):
                return jsonify(error="Cross-origin writes are not allowed"), 403
            if not request.is_json:
                return jsonify(error="Send application/json"), 415

    @app.after_request
    def local_headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(Exception)
    def handle_error(error):
        if isinstance(error, HTTPException):
            return jsonify(error=error.description), error.code
        if isinstance(error, FileNotFoundError):
            return jsonify(error=str(error)), 404
        if isinstance(error, (ValueError, TypeError)):
            return jsonify(error=str(error)), 400
        if isinstance(error, BusyError):
            return jsonify(error=str(error)), 409
        if isinstance(error, sqlite3.Error):
            return jsonify(error="The audit database is temporarily unavailable"), 503
        return jsonify(error="The testing app could not complete this request"), 500

    def body():
        value = request.get_json()
        if not isinstance(value, dict):
            raise TypeError("Send a JSON object")
        return value

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/api/settings")
    def get_settings():
        return jsonify(settings=Settings.public(settings.read()))

    @app.post("/api/settings")
    def save_settings():
        return jsonify(settings=settings.save(body()))

    @app.post("/api/models")
    def list_models():
        body()
        return jsonify(models=asyncio.run(discover_models(settings.read())))

    @app.post("/api/solana/check")
    def check_solana():
        body()

        async def check():
            from .local_solana import ensure_local_solana

            config = await ensure_local_solana(workspace=workspace)
            client = SolanaClient(config)
            try:
                genesis, signer = await client.preflight()
                balance = await client.rpc(
                    "getBalance", [signer, {"commitment": "finalized"}]
                )
                return {
                    "ok": True,
                    "genesis_hash": genesis,
                    "signer": signer,
                    "balance": balance["value"],
                }
            except (ValueError, RuntimeError) as exc:
                return {"ok": False, "error": str(exc)}
            finally:
                await client.close()

        return jsonify(solana=asyncio.run(check()))

    @app.get("/api/runs")
    def list_runs():
        return jsonify(
            runs=[run_summary(directory, run) for directory, run in catalog.entries()],
            jobs=jobs.all(),
        )

    @app.post("/api/runs")
    def start_run():
        return jsonify(job=jobs.start(body())), 202

    @app.get("/api/jobs/<job_id>")
    def get_job(job_id):
        return jsonify(job=jobs.get(job_id))

    @app.post("/api/jobs/<job_id>/stop")
    def stop_job(job_id):
        body()
        return jsonify(job=jobs.stop(job_id))

    @app.get("/api/runs/<run_id>")
    def get_run(run_id):
        directory, run = catalog.find(run_id)
        store = AuditStore(directory / "audit/audit.sqlite3")
        try:
            return jsonify(
                run=run_summary(directory, run, store, include_context=True),
                members=member_details(store, run_id, metadata(directory)),
            )
        finally:
            store.close()

    def page_arguments():
        try:
            cursor, limit = (
                int(request.args.get("cursor", 0)),
                int(request.args.get("limit", 100)),
            )
            agent = (
                int(request.args["agent_id"]) if "agent_id" in request.args else None
            )
        except ValueError:
            raise ValueError("cursor, limit, and agent_id must be integers") from None
        if cursor < 0 or not 1 <= limit <= 1000:
            raise ValueError("Use cursor >= 0 and limit between 1 and 1000")
        platform = request.args.get("platform")
        if platform is not None and not platform:
            raise ValueError("The stream filter must not be empty")
        return cursor, limit, agent, platform

    @app.get("/api/runs/<run_id>/decisions")
    def get_decisions(run_id):
        directory, _run = catalog.find(run_id)
        store = AuditStore(directory / "audit/audit.sqlite3")
        try:
            cursor, limit, agent, platform = page_arguments()
            where, values = "run_id=? AND kind='decision'", [run_id]
            for key, value in (("agent_id", agent), ("platform", platform)):
                if value is not None:
                    where += f" AND {key}=?"
                    values.append(value)
            with store.connect() as db:
                total = db.execute(
                    f"SELECT COUNT(*) FROM events WHERE {where}", values
                ).fetchone()[0]
                decisions = [
                    json.loads(row[0])
                    for row in db.execute(
                        f"SELECT payload FROM events WHERE {where} AND sequence>? ORDER BY sequence LIMIT ?",
                        [*values, cursor, limit],
                    )
                ]
                outcome_map = {decision["event_id"]: [] for decision in decisions}
                if outcome_map:
                    placeholders = ",".join("?" for _ in outcome_map)
                    for row in db.execute(
                        f"SELECT payload FROM events WHERE run_id=? AND kind IN ('outcome','outcome_unknown','swarm_spawn') AND json_extract(payload,'$.decision_id') IN ({placeholders}) ORDER BY sequence",
                        [run_id, *outcome_map],
                    ):
                        event = json.loads(row[0])
                        event["publication_receipts"] = store.receipts(
                            event["event_id"]
                        )
                        outcome_map[event["decision_id"]].append(event)
            for decision in decisions:
                decision["outcomes"] = outcome_map[decision["event_id"]]
                decision["publication_receipts"] = store.receipts(decision["event_id"])
            return jsonify(
                decisions=decisions,
                total=total,
                next_cursor=decisions[-1]["sequence"] if decisions else cursor,
            )
        finally:
            store.close()

    @app.get("/api/runs/<run_id>/events")
    def get_events(run_id):
        directory, _run = catalog.find(run_id)
        store = AuditStore(directory / "audit/audit.sqlite3")
        try:
            cursor, limit, agent, platform = page_arguments()
            events = store.events(
                run_id, cursor=cursor, limit=limit, agent_id=agent, platform=platform
            )
            return jsonify(
                events=events, next_cursor=events[-1]["sequence"] if events else cursor
            )
        finally:
            store.close()

    @app.get("/api/runs/<run_id>/graph")
    def get_graph(run_id):
        directory, _run = catalog.find(run_id)
        store = AuditStore(directory / "audit/audit.sqlite3")

        def generate():
            try:
                yield from graph_stream(store, run_id)
            finally:
                store.close()

        response = Response(
            stream_with_context(generate()), mimetype="application/json"
        )
        if request.args.get("download") == "1":
            response.headers["Content-Disposition"] = (
                f'attachment; filename="{run_id}-decision-graph.json"'
            )
        return response

    @app.get("/api/runs/<run_id>/verify/<event_id>")
    def verify_record(run_id, event_id):
        if not re.fullmatch("[a-f0-9]{64}", event_id):
            raise ValueError("Invalid event ID")
        directory, _run = catalog.find(run_id)
        store = AuditStore(directory / "audit/audit.sqlite3")

        async def check():
            client = SolanaClient(settings.solana_config())
            try:
                result = await verify_event(store, run_id, event_id, client)
                if result["status"] == "not_found":
                    raise FileNotFoundError("Event not found")
                return result
            finally:
                await client.close()

        try:
            return jsonify(verification=asyncio.run(check()))
        finally:
            store.close()

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5080)
    args = parser.parse_args()
    app = create_app()
    print(f"Swarm Audit Test Suite: http://127.0.0.1:{args.port}", flush=True)
    app.run(
        host="127.0.0.1", port=args.port, debug=False, threaded=True, use_reloader=False
    )


if __name__ == "__main__":
    main()
