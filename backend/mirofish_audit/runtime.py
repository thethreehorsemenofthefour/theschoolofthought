"""Shared publication barriers for single- and dual-platform simulations."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from .capture import AgentCapture
from .lease import AuditLease
from .records import CaptureError
from .solana import AuditConfig, MemoPublisher, SolanaClient, enabled
from .store import AuditStore


def store_path(simulation_dir) -> Path:
    return Path(simulation_dir) / "audit" / "audit.sqlite3"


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
            return runtime
        except BaseException:
            lease.release()
            await client.close()
            raise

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
        if failures:
            raise CaptureError(
                "Audit capture incomplete: " + "; ".join(dict.fromkeys(failures))
            )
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

    async def guard(self, awaitable):
        try:
            return await awaitable
        except BaseException as exc:
            await self.abort(exc)
            raise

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
            await self.client.close()
            if self.lease:
                self.lease.release()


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
            await runtime.client.close()
            if runtime.lease:
                runtime.lease.release()
        raise
    else:
        if runtime:
            await runtime.complete()
