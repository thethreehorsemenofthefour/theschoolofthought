"""Shared publication barriers for single- and dual-platform simulations."""

import re
import sqlite3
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



_WORD = re.compile(r"[a-z0-9']+")
_SMALL = {"the", "and", "that", "this", "with", "from", "for", "are", "was", "will", "would", "should", "have",
          "has", "not", "but", "its", "our", "their", "they", "them", "than", "then", "there", "these", "those",
          "into", "about", "over", "under", "also", "been", "being", "were", "which", "while", "when", "what"}


def _grams(words, n=3):
    return set(zip(*[words[i:] for i in range(n)])) if len(words) >= n else set()


def too_similar(a: str, b: str) -> bool:
    """True when two texts say the same thing: a shared opening, shared phrases, or the same vocabulary."""
    if not a or not b:
        return False
    a_norm, b_norm = " ".join(a.lower().split()), " ".join(b.lower().split())
    if len(a_norm) >= 40 and a_norm[:80] == b_norm[:80]:
        return True
    wa, wb = _WORD.findall(a_norm), _WORD.findall(b_norm)
    ga, gb = _grams(wa), _grams(wb)
    if ga and gb and len(ga & gb) / len(ga | gb) >= 0.45:
        return True
    sa = {w for w in wa if len(w) > 3 and w not in _SMALL}
    sb = {w for w in wb if len(w) > 3 and w not in _SMALL}
    return len(sa) >= 8 and len(sb) >= 8 and len(sa & sb) / len(sa | sb) >= 0.6

class AuditRuntime:
    def __init__(self, store, run_id, client, platforms, profiles, stop=None):
        self.store, self.run_id, self.client = store, run_id, client
        self.platforms, self.profiles, self.stop = set(platforms), profiles, stop
        self.timeline = {}   # platform -> accepted posts, in order (for other agents' state cards)
        self.latest = {}     # (platform, agent_id) -> latest annotation (stance, main points)
        self.db_paths = {}   # platform -> OASIS database, for author lookups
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
        # Only decisions with words can take a stance: the annotator never sees what a like or a
        # repost pointed at, so scoring them produced a 0.0 that dragged every average to neutral
        decisions = [d for d in self.store.events(self.run_id, platform=platform, round_num=number,
                                                  kind="decision", limit=1_000_000)
                     if d.get("summary_source") == "model" and str(d.get("action", "")).upper() in self.SCORED_ACTIONS]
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
                self.latest[(platform, decision.get("agent_id"))] = {
                    "round": number, "stance": result["stance"], "main_points": result["main_points"]}
            if missing:
                self.store.append(self.run_id, "annotation_error", platform=platform, round_num=number,
                                  decision_ids=missing, reason=reason[:300])

    # ---- behaviour rules: what an agent may not do, and what it is reminded of before each turn

    SELF_TARGET = {"follow": "followee_id", "unfollow": "followee_id", "mute": "mutee_id", "unmute": "mutee_id"}
    POST_TARGET = {"like_post", "dislike_post", "repost", "quote_post", "upvote_post", "downvote_post"}
    COMMENT_TARGET = {"like_comment", "dislike_comment"}
    TEXT_ACTIONS = {"create_post", "create_comment", "quote_post"}
    SCORED_ACTIONS = {"CREATE_POST", "CREATE_COMMENT", "QUOTE_POST", "INTERVIEW"}

    def _author_of(self, platform, table, key, value):
        path = self.db_paths.get(platform)
        if not path or value is None:
            return None
        try:
            with sqlite3.connect(path) as db:
                row = db.execute(f"SELECT u.agent_id FROM {table} t JOIN user u ON u.user_id = t.user_id "
                                 f"WHERE t.{key} = ?", (int(value),)).fetchone()
            return row[0] if row else None
        except Exception:
            return None

    @staticmethod
    def _text_of(name, args):
        return (args.get("quote_content") if name == "quote_post" else args.get("content")) or ""

    def policy_reason(self, capture, name, args):
        """Why this action is refused, or None. A refusal is recorded as a failed outcome."""
        name = str(name).lower()
        if name in self.SELF_TARGET:
            if str(args.get(self.SELF_TARGET[name])) == str(capture.agent_id):
                return "You cannot do that to your own account."
        elif name in self.POST_TARGET:
            if self._author_of(capture.platform, "post", "post_id", args.get("post_id")) == capture.agent_id:
                return "That is your own post; you cannot like, vote on or repost it."
        elif name in self.COMMENT_TARGET:
            if self._author_of(capture.platform, "comment", "comment_id", args.get("comment_id")) == capture.agent_id:
                return "That is your own comment; you cannot vote on it."
        if name in self.TEXT_ACTIONS:
            text = self._text_of(name, args)
            for round_no, earlier in reversed(capture.said[-12:]):
                if too_similar(text, earlier):
                    return (f"This repeats what you already said in round {round_no}. Post only new information, "
                            "a changed position, an offer or a reply to something new; otherwise call do_nothing.")
        return None

    def note_action(self, capture, name, args, supplied):
        """Remember accepted posts: for the repetition rule and for other agents' state cards."""
        name = str(name).lower()
        text = self._text_of(name, args).strip() if name in self.TEXT_ACTIONS else ""
        if not text:
            return
        capture.said.append((capture.round_num, text))
        self.timeline.setdefault(capture.platform, []).append({
            "round": capture.round_num, "agent_id": capture.agent_id, "text": text,
            "kind": "event" if supplied and capture.round_num >= 1 else "post"})

    def _name(self, agent_id):
        return self.profiles.get(agent_id, {}).get("entity_name") or f"agent {agent_id}"

    def state_card(self, capture):
        """The agent's own record and what changed since its last turn, shown before it acts."""
        lines = [f"# Your record so far ({self._name(capture.agent_id)}, round {capture.round_num})"]
        profile = self.profiles.get(capture.agent_id, {})
        anchor = profile.get("stance_score")
        if profile.get("wants") or profile.get("red_lines") or profile.get("would_change_if"):
            lines.append(f"- Your position: {profile.get('wants') or '-'} You will not accept: {profile.get('red_lines') or '-'} "
                         f"You change your stance only if: {profile.get('would_change_if') or '-'}")
        latest = self.latest.get((capture.platform, capture.agent_id))
        if latest and isinstance(latest.get("stance"), (int, float)):
            s = latest["stance"]
            lean = "for" if s > 0.15 else "against" if s < -0.15 else "undecided"
            points = "; ".join(latest.get("main_points") or [])[:240]
            lines.append(f"- Your stance on the question so far: {lean} ({s:+.2f}); round {latest['round']}: {points}")
            if isinstance(anchor, (int, float)) and abs(s - anchor) > 0.4:
                lines.append(f"- Your stated stance ({s:+.2f}) has drifted from your position ({anchor:+.2f}). Unless a "
                             "development above meets your condition, return to your position and say where you disagree.")
        if capture.said:
            round_no, text = capture.said[-1]
            lines.append(f"- You have posted {len(capture.said)} times; your last post (round {round_no}): \"{text[:160]}\"")
        since = capture.last_turn_round if capture.last_turn_round is not None else 0
        others = [e for e in self.timeline.get(capture.platform, []) if e["round"] > since and e["agent_id"] != capture.agent_id]
        for e in [e for e in others if e["kind"] == "event"][-3:]:
            lines.append(f"- New development (round {e['round']}), announced by {self._name(e['agent_id'])}: \"{e['text'][:200]}\"")
        posts = [e for e in others if e["kind"] != "event"]
        if posts:
            newest = "; ".join(f"{self._name(e['agent_id'])}: \"{e['text'][:90]}\"" for e in posts[-3:])
            lines.append(f"- Since your last turn: {len(posts)} new posts by others. Newest: {newest}")
        elif capture.last_turn_round is not None:
            lines.append("- Since your last turn: nothing new from others.")
        lines.append("Rules: hold your position unless your condition is met; agreement is not a goal. Before you agree with "
                     "anyone, answer the post you most disagree with. Do not restate a position you already stated. Act only "
                     "if you have new information, a changed position, a commitment, an offer, or a reply to something new; "
                     "otherwise call do_nothing. Likes and reposts are not progress. Attribute statements to the account that "
                     "made them, as shown in the feed. State facts about your own organisation only when your profile supports them.")
        return "\n".join(lines)

    def with_state_card(self, capture, args, kwargs):
        """Append the state card to the turn's last user message (a copy; the agent's memory is untouched)."""
        messages = kwargs.get("openai_messages", args[0] if args else None)
        if not isinstance(messages, list) or not messages:
            return args, kwargs
        for i in range(len(messages) - 1, -1, -1):
            m = messages[i]
            if isinstance(m, dict) and m.get("role") == "user" and isinstance(m.get("content"), str):
                patched = list(messages)
                patched[i] = dict(m, content=m["content"] + "\n\n" + self.state_card(capture))
                if "openai_messages" in kwargs:
                    return args, dict(kwargs, openai_messages=patched)
                return (patched,) + tuple(args[1:]), kwargs
        return args, kwargs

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
        self.db_paths[platform] = getattr(getattr(env, "platform", None), "db_path", None)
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
