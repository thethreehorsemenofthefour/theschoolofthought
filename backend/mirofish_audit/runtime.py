"""Shared publication barriers for single- and dual-platform simulations."""

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from .annotator import PartialAnnotation, create_annotator
from .capture import AgentCapture
from .lease import AuditLease
from .records import CaptureError
from .solana import AuditConfig, MemoPublisher, SolanaClient, enabled
from .store import AuditStore


def store_path(simulation_dir) -> Path:
    return Path(simulation_dir) / "audit" / "audit.sqlite3"


def strict() -> bool:
    """MIROFISH_AUDIT_STRICT=false lets a round continue past rejected actions.

    Rejected actions are still recorded as capture_error events and never run.
    Strict (the default) stops the run on the first capture failure.
    """
    value = os.environ.get("MIROFISH_AUDIT_STRICT", "true").lower()
    if value not in ("true", "false"):
        raise ValueError("MIROFISH_AUDIT_STRICT must be true or false")
    return value == "true"


def validate_start(simulation_dir):
    """Reject bad audit configuration before a subprocess or STARTING state."""
    if not enabled():
        return
    path = store_path(simulation_dir)
    if path.exists():
        store = AuditStore(path)
        with store.connect() as db:
            pending = db.execute("""SELECT 1 FROM events e LEFT JOIN event_batches eb ON e.event_id=eb.event_id
                LEFT JOIN batches b ON b.batch_id=eb.batch_id WHERE b.state IS NULL OR b.state!='finalized' LIMIT 1""").fetchone()
        if pending:
            raise ValueError(
                "Recover pending audit publication before starting a new run"
            )

    async def check():
        client = SolanaClient(AuditConfig.from_env())
        try:
            await client.preflight()
        finally:
            await client.close()

    asyncio.run(check())


class AuditRuntime:
    def __init__(self, store, run_id, client, platforms, profiles, stop=None):
        self.store, self.run_id, self.client = store, run_id, client
        self.platforms, self.profiles, self.stop = set(platforms), profiles, stop
        self.publisher = MemoPublisher(store, run_id, client)
        self.captures = {}
        self.rounds = {}
        self.last_rounds = {}
        self.arrivals = {}
        self.barriers = {}
        self.publication_lock = asyncio.Lock()
        self.command_lock = asyncio.Lock()
        self.failure = None
        self.lease = None
        self.annotator = None
        self.assumptions = []
        self.question = None

    @classmethod
    async def create(cls, simulation_dir, config, platforms, stop=None):
        if not enabled():
            path = store_path(simulation_dir)
            if path.exists():
                store = AuditStore(path)
                run_id = store.create_run(
                    config.get("simulation_id", Path(simulation_dir).name), "", ""
                )
                store.set_status(run_id, "unaudited")
            return None
        client = SolanaClient(AuditConfig.from_env())
        lease = AuditLease(
            store_path(simulation_dir).with_suffix(".producer.lock")
        ).acquire()
        try:
            genesis, signer = await client.preflight()
            store = AuditStore(store_path(simulation_dir))
            with store.connect() as db:
                unfinished = db.execute("""SELECT run_id FROM runs WHERE run_id IN
                    (SELECT e.run_id FROM events e LEFT JOIN event_batches eb ON e.event_id=eb.event_id
                     LEFT JOIN batches b ON b.batch_id=eb.batch_id WHERE b.state IS NULL OR b.state!='finalized') LIMIT 1""").fetchone()
            if unfinished:
                raise ValueError(
                    "Recover pending audit publication before starting a new run"
                )
            run_id = store.create_run(
                config.get("simulation_id", Path(simulation_dir).name), genesis, signer
            )
            profiles = {p["agent_id"]: p for p in config.get("agent_configs", [])}
            runtime = cls(store, run_id, client, platforms, profiles, stop)
            runtime.lease = lease
            store.append(
                run_id,
                "run_start",
                simulation_id=config.get("simulation_id"),
                genesis_hash=genesis,
                signer=signer,
                platforms=sorted(platforms),
                agents=[
                    {
                        "agent_id": key,
                        "entity_uuid": value.get("entity_uuid"),
                        "name": value.get("entity_name"),
                    }
                    for key, value in profiles.items()
                ],
            )
            runtime.record_inputs(config)
            runtime.annotator = create_annotator()
            return runtime
        except BaseException:
            lease.release()
            await client.close()
            raise

    def record_inputs(self, config):
        """Record the market question, assumptions, data snapshots and forecasts.

        They are appended right after run_start, so they are anchored with the
        first batch, before any agent acts.
        """
        question = config.get("audit_question")
        if question is not None:
            if not isinstance(question, str) or not question.strip():
                raise ValueError("audit_question must be non-empty text")
            self.question = question.strip()
            self.store.append(self.run_id, "question", text=self.question)
        seen = set()
        for item in config.get("audit_assumptions") or []:
            if (not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip()
                    or not isinstance(item.get("text"), str) or not item["text"].strip()):
                raise ValueError("Each audit assumption needs an id and text")
            if item["id"] in seen:
                raise ValueError(f"Duplicate audit assumption id: {item['id']}")
            seen.add(item["id"])
            self.assumptions.append({"id": item["id"], "text": item["text"]})
            self.store.append(self.run_id, "assumption", assumption_id=item["id"], text=item["text"])
        for kind, key in (("data_snapshot", "audit_data_snapshots"), ("forecast", "audit_forecasts")):
            for item in config.get(key) or []:
                if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                    raise ValueError(f"Each entry in {key} needs an id")
                self.store.append(self.run_id, kind, item=item)

    def _annotation_input(self, decision):
        reasoning = None
        if decision.get("reasoning_sha256"):
            row = self.store.reasoning(decision["reasoning_sha256"])
            if row:
                reasoning = row["text"][: self.annotator.config.max_reasoning_chars]
        args = decision.get("action_args") or {}
        content = next((args[k] for k in ("content", "quote_content") if isinstance(args.get(k), str)), None)
        profile = self.profiles.get(decision.get("agent_id"), {})
        return {
            "decision_id": decision["event_id"],
            "agent": profile.get("entity_name") or f"agent {decision.get('agent_id')}",
            "action": decision.get("action"),
            "content": content[:600] if content else None,
            "decision_summary": decision.get("decision_summary"),
            "selection_reasons": decision.get("selection_reasons"),
            "salient_observations": decision.get("salient_observations"),
            "exposed_reasoning": reasoning,
        }

    async def annotate(self, platform, number):
        """Tag this round's model decisions; failures are recorded, not fatal."""
        if self.annotator is None:
            return
        decisions = [d for d in self.store.events(self.run_id, platform=platform, round_num=number,
                                                  kind="decision", limit=1_000_000)
                     if d.get("summary_source") == "model"]
        size = self.annotator.config.batch_size
        for start in range(0, len(decisions), size):
            chunk = decisions[start:start + size]
            missing, reason = [], None
            try:
                results = await self.annotator.annotate(
                    [self._annotation_input(d) for d in chunk], self.assumptions, self.question)
            except PartialAnnotation as exc:
                results, missing, reason = exc.results, exc.missing, str(exc)
            except Exception as exc:
                results, missing, reason = [], [d["event_id"] for d in chunk], str(exc)
            by_id = {result["decision_id"]: result for result in results}
            for decision in chunk:
                result = by_id.get(decision["event_id"])
                if result is None:
                    continue
                self.store.append(
                    self.run_id, "annotation", platform=platform, round_num=number,
                    decision_id=decision["event_id"], subject_agent_id=decision.get("agent_id"),
                    annotator_model=self.annotator.config.model,
                    basis="exposed_reasoning" if decision.get("reasoning_sha256") else "stated_summary",
                    reasoning_sha256=decision.get("reasoning_sha256"),
                    main_points=result["main_points"], stance=result["stance"],
                    assumptions=result["assumptions"])
            if missing:
                self.store.append(self.run_id, "annotation_error", platform=platform, round_num=number,
                                  decision_ids=missing, reason=reason[:300])

    async def close(self):
        """Release everything the runtime holds: annotator, RPC client, store and lease."""
        try:
            if self.annotator is not None:
                await self.annotator.close()
            if self.client is not None:
                await self.client.close()
        finally:
            if hasattr(self.store, "close"):
                self.store.close()
            if self.lease:
                self.lease.release()

    def bind(self, env, platform, *, tool_factory=None):
        for agent_id, agent in env.agent_graph.get_agents():
            capture = AgentCapture(
                self,
                platform,
                agent_id,
                self.profiles.get(agent_id, {}).get("entity_uuid"),
            )
            capture.install(agent, tool_factory=tool_factory)
            self.captures[platform, agent_id] = capture
        original_step = env.step

        async def step(actions):
            if platform in self.rounds:
                return await self._execute(platform, actions, original_step)
            # IPC interviews happen after the main loop. Each command is an
            # independent publication checkpoint and returns only after finality.
            async with self.command_lock:
                number = self.last_rounds.get(platform, 0) + 1
                self.begin_round(platform, number)
                try:
                    result = await self._execute(platform, actions, original_step)
                    await self.annotate(platform, number)
                    self.store.append(
                        self.run_id,
                        "command_manifest",
                        platform=platform,
                        round_num=number,
                        participants=sorted(agent.social_agent_id for agent in actions),
                    )
                    async with self.publication_lock:
                        await self.publisher.flush(self.stop)
                    return result
                except BaseException as exc:
                    await self.abort(exc)
                    raise
                finally:
                    self.rounds.pop(platform, None)
                    self.last_rounds[platform] = number

        env.step = step

    def begin_round(self, platform, number):
        if self.failure:
            raise CaptureError(self.failure)
        self.rounds[platform] = number
        for (p, _), capture in self.captures.items():
            if p == platform:
                capture.round_num, capture.seen, capture.errors = number, 0, []

    async def _execute(self, platform, actions, original_step):
        result = await original_step(actions)
        failures = []
        for agent, selected in actions.items():
            capture = self.captures[platform, agent.social_agent_id]
            choices = selected if isinstance(selected, list) else [selected]
            expects_summary = any(
                type(choice).__name__ in ("LLMAction", "ManualAction")
                for choice in choices
            )
            if expects_summary and not capture.seen:
                capture.fail("Selected agent returned without any recorded decision")
            failures.extend(capture.errors)
        if failures and strict():
            raise CaptureError(
                "Audit capture incomplete: " + "; ".join(dict.fromkeys(failures))
            )
        # Non-strict: each rejected action is already a capture_error event and was
        # never executed, so the round can continue without unaudited actions.
        return result

    async def _wait_barrier(self, future):
        if self.stop is None:
            return await asyncio.shield(future)
        stop_task = asyncio.create_task(self.stop.wait())
        try:
            done, _ = await asyncio.wait(
                [future, stop_task], return_when=asyncio.FIRST_COMPLETED
            )
            if stop_task in done and self.stop.is_set():
                raise asyncio.CancelledError
            return await asyncio.shield(future)
        finally:
            stop_task.cancel()
            await asyncio.gather(stop_task, return_exceptions=True)

    async def end_round(self, platform, number, participants):
        if self.failure:
            raise CaptureError(self.failure)
        if self.rounds.get(platform) != number:
            raise RuntimeError("Audit round boundary does not match its producer")
        await self.annotate(platform, number)
        with self.store.connect() as db:
            ids = [
                r[0]
                for r in db.execute(
                    "SELECT event_id FROM events WHERE run_id=? AND platform=? AND round_num=? ORDER BY sequence",
                    (self.run_id, platform, number),
                )
            ]
        from .records import digest

        self.store.append(
            self.run_id,
            "round_manifest",
            platform=platform,
            round_num=number,
            participants=sorted(set(participants)),
            record_count=len(ids),
            records_digest=digest(ids),
        )
        self.rounds.pop(platform)
        self.last_rounds[platform] = number
        future = self.barriers.setdefault(
            number, asyncio.get_running_loop().create_future()
        )
        arrivals = self.arrivals.setdefault(number, set())
        if platform in arrivals:
            raise RuntimeError("Duplicate audit round arrival")
        arrivals.add(platform)
        if arrivals == self.platforms:
            try:
                async with self.publication_lock:
                    await self.publisher.flush(self.stop)
                future.set_result(None)
            except BaseException as exc:
                await self.abort(exc)
                raise
        try:
            await self._wait_barrier(future)
        finally:
            if future.done() and self.arrivals.get(number) == self.platforms:
                self.barriers.pop(number, None)
                self.arrivals.pop(number, None)

    async def abort(self, exc):
        if self.stop is not None:
            self.stop.set()
        self.failure = (
            type(exc).__name__ if isinstance(exc, asyncio.CancelledError) else str(exc)
        )
        self.store.set_status(
            self.run_id,
            "interrupted"
            if isinstance(exc, asyncio.CancelledError)
            else "capture_failed",
            self.failure,
        )
        for future in self.barriers.values():
            if not future.done():
                future.set_exception(CaptureError(self.failure))
                future.exception()  # observed even if the peer was cancelled

    async def complete(self):
        try:
            if self.failure or (self.stop and self.stop.is_set()):
                self.store.set_status(self.run_id, "interrupted", self.failure)
                return
            status = self.store.status(self.run_id)
            self.store.append(
                self.run_id,
                "run_manifest",
                record_count=status["records"],
                platform_rounds=self.last_rounds,
                outcome="completed",
            )
            async with self.publication_lock:
                await self.publisher.flush(self.stop)
            self.store.set_status(self.run_id, "completed")
        finally:
            await self.close()


async def create_runtime(simulation_dir, config, platforms, stop=None):
    return await AuditRuntime.create(simulation_dir, config, platforms, stop)


@asynccontextmanager
async def audit_session(simulation_dir, config, platforms, stop=None):
    runtime = await create_runtime(simulation_dir, config, platforms, stop)
    try:
        yield runtime
    except BaseException as exc:
        if runtime:
            await runtime.abort(exc)
            await runtime.close()
        raise
    else:
        if runtime:
            await runtime.complete()
