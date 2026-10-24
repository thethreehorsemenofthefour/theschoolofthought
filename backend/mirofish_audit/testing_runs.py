"""Model-driven orchestration with complete input/output capture and local Solana."""

import asyncio
import copy
import ipaddress
import json
import threading
import uuid
from pathlib import Path
from urllib.parse import urlparse

from .lease import AuditLease
from .local_model import MANAGED_BASE_URL
from .model_config import create_model_client
from .records import CaptureError, canonical, digest, summary_fields
from .solana import PROJECT_ROOT, AuditConfig, MemoPublisher, SolanaClient
from .store import AuditStore

EXPLANATION = (
    "Provide a concise explicit decision_summary, selection_reasons (nonempty string list), "
    "and salient_observations (string list, may be empty). Do not provide private internal "
    "reasoning or an internal chain-of-thought transcript. "
)
EXPLANATION_EXAMPLE = {
    "decision_summary": "Brief explanation of the actual choice",
    "selection_reasons": ["A stated reason for that choice"],
    "salient_observations": [],
}
RESPONSE_EXAMPLE_MARKER = (
    "\nUse exactly these envelope field names and list/object types; output and "
    "member context may have any JSON type. Replace the example values "
    "with your actual task-specific response; do not copy the placeholders:\n"
)
ORCHESTRATOR_PERSONA = (
    "Create the smallest useful team and number of steps for the input, then combine "
    "the members' results into a final output."
)


def _failure_reason(error):
    if isinstance(
        error, (ValueError, TypeError, CaptureError, IndexError, AttributeError)
    ):
        return "Model response could not be validated"
    return {
        400: "Provider rejected the request; check the model and its JSON support",
        401: "Provider authentication failed; check the API key",
        402: "Provider credits are depleted; add credits or use another API key",
        403: "Provider access was denied; check the API key and model access",
        404: "Provider endpoint or model was not found",
        429: "Provider rate or quota limit was reached",
    }.get(getattr(error, "status_code", None), "Model request failed")


def _local_host(hostname):
    if hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname or "").is_loopback
    except ValueError:
        return False


def _validate_options(options):
    if "mode" in options or "members" in options:
        raise ValueError("Runs are model-driven; the orchestrator creates the members")
    if "rounds" in options and (
        type(options["rounds"]) is not int or options["rounds"] < 1
    ):
        raise ValueError("rounds must be a positive integer")
    if "context" not in options:
        raise ValueError("Provide a context value, including null for an empty context")
    canonical(options["context"])


def _json_object(value):
    if isinstance(value, str):
        value = value.strip()
        if value.startswith("```json") and value.endswith("```"):
            value = value[7:-3].strip()
        value = json.loads(value)
    if not isinstance(value, dict):
        raise CaptureError("A model response must be a JSON object")
    canonical(value)
    return value


def _parse_plan(value):
    plan = copy.deepcopy(_json_object(value))
    _, summary = summary_fields(plan)
    if type(plan.get("rounds")) is not int or plan["rounds"] < 1:
        raise CaptureError("The orchestrator must choose a positive number of steps")
    members = plan.get("members")
    if not isinstance(members, list) or not members:
        raise CaptureError("The orchestrator must create at least one member")
    for member in members:
        if (
            not isinstance(member, dict)
            or not isinstance(member.get("name"), str)
            or not member["name"].strip()
            or not isinstance(member.get("persona"), str)
        ):
            raise CaptureError(
                "Each generated member needs a name and text instructions"
            )
        member["name"] = member["name"].strip()
        canonical(member.get("context"))
    return plan, summary


def _parse_decision(value):
    value = _json_object(value)
    if "output" not in value:
        raise CaptureError("A decision must include an output value")
    action = value.get("action")
    if action is None:
        action = "RESPOND"
    if not isinstance(action, str):
        raise CaptureError("An action label must be text")
    arguments = value.get("action_args", {})
    if not isinstance(arguments, dict):
        raise CaptureError("action_args must be an object")
    _, summary = summary_fields(value)
    return action, arguments, summary, value["output"]


def _messages(system, data, example):
    return [
        {
            "role": "system",
            "content": system
            + RESPONSE_EXAMPLE_MARKER
            + json.dumps(example, ensure_ascii=False),
        },
        {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
    ]


def _request_messages(messages, response_format):
    if response_format["type"] != "json_schema":
        return messages
    # Only the controlled system message owns the example suffix.
    system = messages[0]
    return [
        {**system, "content": system["content"].partition(RESPONSE_EXAMPLE_MARKER)[0]},
        *messages[1:],
    ]


def _planning_prompt(context, rounds):
    return _messages(
        "You orchestrate a task-agnostic swarm. Choose the smallest useful team and number of steps "
        "based on the supplied input. Create complementary members only when they help the task. "
        "Do not assume a social platform or impose a domain on the input. Return a JSON object "
        "with members (nonempty list of objects containing name, persona instructions, and optional "
        "arbitrary JSON context), rounds (positive integer), and the explanation fields. "
        "If requested_rounds is supplied, use that number of steps. " + EXPLANATION,
        {"task": "SPAWN_SWARM", "context": context, "requested_rounds": rounds},
        {
            "members": [
                {
                    "name": "Task-specific specialist",
                    "persona": "Instructions tailored to the supplied task",
                    "context": None,
                }
            ],
            "rounds": 1,
            **EXPLANATION_EXAMPLE,
        },
    )


def _prompt(member, input_context, step):
    return _messages(
        "You are a member of a task-agnostic swarm. Work on the supplied input using your persona, "
        "original context, individual context, and all earlier outputs provided. Return a JSON object "
        "with output (any JSON value including text, object, array, scalar, or null) and the explanation "
        "fields. Optional action is any descriptive text label (default RESPOND), and action_args is "
        "an object (default {}). An action label describes your output; it does not execute a tool. "
        + EXPLANATION,
        {
            "task": "MEMBER_DECISION",
            "agent_id": member["agent_id"],
            "name": member["name"],
            "persona": member.get("persona", ""),
            "step": step,
            "input_context": input_context,
        },
        {
            "output": "The actual task result; any JSON value is allowed",
            **EXPLANATION_EXAMPLE,
        },
    )


def _synthesis_prompt(input_context):
    return _messages(
        "You orchestrated this swarm. Combine its recorded outputs into the final result requested "
        "by the original context. Preserve uncertainty and disagreements where relevant. Return a JSON "
        "object with output (any JSON value) and the explanation fields. "
        + EXPLANATION,
        {"task": "SYNTHESIZE", "input_context": input_context},
        {
            "output": "The actual final result; any JSON value is allowed",
            **EXPLANATION_EXAMPLE,
        },
    )


def _response_format(settings, *, planning=False):
    """Constrain envelopes only on the bundled llama.cpp endpoint."""
    if (
        settings.get("provider") != "local"
        or (settings.get("llm_base_url") or MANAGED_BASE_URL).rstrip("/")
        != MANAGED_BASE_URL
    ):
        return {"type": "json_object"}
    text = {"type": "string", "minLength": 1}
    explanation = {
        "decision_summary": text,
        "selection_reasons": {"type": "array", "items": text, "minItems": 1},
        "salient_observations": {"type": "array", "items": text},
    }
    if planning:
        properties = {
            "members": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "properties": {
                        "name": text,
                        "persona": {"type": "string"},
                        "context": {},
                    },
                    "required": ["name", "persona"],
                    "additionalProperties": False,
                },
            },
            "rounds": {"type": "integer", "minimum": 1},
            **explanation,
        }
    else:
        properties = {"output": {}, **explanation}
    required = list(properties)
    if not planning:
        properties.update(
            action={"type": "string"},
            action_args={"type": "object", "additionalProperties": True},
        )
    # The pinned server reads json_schema.schema; the wrapper must remain.
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "mirofish_plan" if planning else "mirofish_decision",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": properties,
                "required": required,
                "additionalProperties": False,
            },
        },
    }


async def _interruptible(awaitable, stop):
    work = asyncio.ensure_future(awaitable)
    stopping = asyncio.create_task(stop.wait())
    try:
        done, _ = await asyncio.wait(
            (work, stopping), return_when=asyncio.FIRST_COMPLETED
        )
        if stopping in done and stop.is_set():
            work.cancel()
            await asyncio.gather(work, return_exceptions=True)
            raise asyncio.CancelledError
        return await work
    finally:
        stopping.cancel()
        await asyncio.gather(stopping, return_exceptions=True)


async def run_test(
    directory: Path, options: dict, settings: dict, progress, stop: threading.Event
) -> dict:
    """Create the swarm, run it, and synthesize an output with finalized checkpoints."""
    _validate_options(options)
    models = {
        role: settings.get(f"{role}_model", "").strip()
        for role in ("orchestrator", "swarm")
    }
    if not all(models.values()):
        raise ValueError("Choose orchestrator and swarm models before running")
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    keypair = Path(settings.get("solana_keypair_path", ".local/solana/payer.json"))
    keypair = keypair if keypair.is_absolute() else PROJECT_ROOT / keypair
    rpc_url = settings.get("solana_rpc_url", "http://127.0.0.1:8899")
    parsed_rpc = urlparse(rpc_url)
    if parsed_rpc.scheme not in ("http", "https") or not _local_host(
        parsed_rpc.hostname
    ):
        raise ValueError("The testing suite requires a self-hosted loopback Solana RPC")
    if (
        parsed_rpc.username
        or parsed_rpc.password
        or parsed_rpc.query
        or parsed_rpc.fragment
    ):
        raise ValueError(
            "The local Solana RPC URL must not contain credentials or query parameters"
        )
    client = SolanaClient(
        AuditConfig(
            rpc_url=rpc_url,
            keypair_path=keypair,
            expected_genesis_hash=settings.get("expected_genesis_hash") or None,
        )
    )
    orchestrator = {
        "name": "Orchestrator",
        "persona": ORCHESTRATOR_PERSONA,
        "agent_id": -1,
        "entity_uuid": str(uuid.uuid4()),
        "role": "orchestrator",
    }
    scenario = {
        "schema_version": 1,
        "simulation_id": directory.name,
        "context": options["context"],
        "mode": "model",
        "model_provider": settings.get("provider"),
        "orchestrator_model": models["orchestrator"],
        "swarm_model": models["swarm"],
    }
    store = run_id = model_client = None
    model_calls, rounds = 0, 0
    members = []
    platform = "swarm"
    outputs = []
    async_stop = asyncio.Event()
    lease = AuditLease(directory / "audit/audit.producer.lock")

    async def watch_stop():
        while not stop.is_set():
            await asyncio.sleep(0.1)
        async_stop.set()

    watcher = asyncio.create_task(watch_stop())

    def write(name, value):
        (directory / name).write_text(json.dumps(value, ensure_ascii=False, indent=2))

    def notify(status, step, message):
        progress(
            {
                "status": status,
                "round": step,
                "total_rounds": rounds,
                "run_id": run_id,
                "message": message,
                "model_calls": model_calls,
                "member_count": len(members),
                "orchestrator_model": models["orchestrator"],
                "swarm_model": models["swarm"],
            }
        )

    def actor_fields(actor, step, input_context):
        return {
            "platform": platform,
            "round_num": step,
            "agent_id": actor["agent_id"],
            "entity_uuid": actor["entity_uuid"],
            "agent_name": actor["name"],
            "role": actor.get("role", "member"),
            "input_context": input_context,
            "context_parent_ids": [
                item["event_id"] for item in input_context.get("prior_outputs", [])
            ],
        }

    def record_decision(actor, step, input_context, selected):
        action, arguments, summary, output = selected
        return store.append(
            run_id,
            "decision",
            **actor_fields(actor, step, input_context),
            action=action,
            action_args=arguments,
            output=output,
            **summary,
            summary_source="model",
            model=models["orchestrator" if actor["agent_id"] == -1 else "swarm"],
        )

    def record_outcome(actor, step, decision):
        store.append(
            run_id,
            "outcome",
            platform=platform,
            round_num=step,
            agent_id=actor["agent_id"],
            entity_uuid=actor["entity_uuid"],
            agent_name=actor["name"],
            role=actor.get("role", "member"),
            action=decision["action"],
            decision_id=decision["event_id"],
            success=True,
            result={"output": decision["output"]},
        )

    async def request(model, messages, *, planning=False):
        nonlocal model_calls
        model_calls += 1
        response_format = _response_format(settings, planning=planning)
        response = await model_client.chat.completions.create(
            model=model,
            messages=_request_messages(messages, response_format),
            response_format=response_format,
        )
        return response.choices[0].message.content

    async def failure(actor, step, input_context, error):
        reason = _failure_reason(error)
        store.append(
            run_id,
            "capture_error",
            **actor_fields(actor, step, input_context),
            reason=reason,
            error_type=type(error).__name__,
            **(
                {"validation_error": str(error)}
                if isinstance(error, CaptureError)
                else {}
            ),
        )
        notify("waiting_for_finality", step, "Finalizing the captured failure")
        await publisher.flush(async_stop)
        raise CaptureError(reason) from None

    try:
        lease.acquire()
        if stop.is_set():
            return {
                "status": "stopped",
                "simulation_id": directory.name,
                "model_calls": 0,
            }
        write("scenario.json", scenario)
        notify("running", 0, "Checking the local Solana signer and ledger")
        genesis, signer = await _interruptible(client.preflight(), async_stop)
        store = AuditStore(directory / "audit/audit.sqlite3")
        run_id = store.create_run(directory.name, genesis, signer)
        scenario["run_id"] = run_id
        write("scenario.json", scenario)
        store.append(
            run_id,
            "run_start",
            simulation_id=directory.name,
            context=options["context"],
            mode="model",
            platform=platform,
            genesis_hash=genesis,
            signer=signer,
            agents=[orchestrator],
            orchestrator_model=models["orchestrator"],
            swarm_model=models["swarm"],
            summary_source="model",
        )
        publisher = MemoPublisher(store, run_id, client)
        model_client = create_model_client(settings)
        planning_context = {
            "context": options["context"],
            "requested_rounds": options.get("rounds"),
            "prior_outputs": [],
        }
        notify("planning", 0, "Creating the swarm from your input")
        try:
            raw = await _interruptible(
                request(
                    models["orchestrator"],
                    _planning_prompt(options["context"], options.get("rounds")),
                    planning=True,
                ),
                async_stop,
            )
            plan, summary = _parse_plan(raw)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 -- persist provider failures before stopping
            await failure(orchestrator, 0, planning_context, error)
        rounds = options.get("rounds", plan["rounds"])
        members = [
            {
                **member,
                "agent_id": index,
                "entity_uuid": str(uuid.uuid4()),
                "role": "member",
            }
            for index, member in enumerate(plan["members"])
        ]
        decision = record_decision(
            orchestrator, 0, planning_context, ("SPAWN_SWARM", {}, summary, plan)
        )
        store.append(
            run_id,
            "swarm_spawn",
            platform=platform,
            round_num=0,
            agent_id=-1,
            agent_name=orchestrator["name"],
            entity_uuid=orchestrator["entity_uuid"],
            role="orchestrator",
            decision_id=decision["event_id"],
            agents=members,
            total_rounds=rounds,
            success=True,
            result={"members": members, "total_rounds": rounds},
        )
        scenario.update(members=members, rounds=rounds, plan=plan)
        write("scenario.json", scenario)
        write("profiles.json", members)
        write(
            "simulation_config.json",
            {
                "simulation_id": directory.name,
                "time_config": {"total_rounds": rounds},
                "agent_configs": [
                    {**member, "entity_name": member["name"]} for member in members
                ],
            },
        )
        write(
            "outputs.json",
            {"run_id": run_id, "context": options["context"], "outputs": outputs},
        )
        notify("waiting_for_finality", 0, "Finalizing the orchestrator's team and plan")
        await publisher.flush(async_stop)
        concurrency = asyncio.Semaphore(4)

        async def choose(member, input_context, step):
            async with concurrency:
                if async_stop.is_set():
                    raise asyncio.CancelledError
                return _parse_decision(
                    await request(models["swarm"], _prompt(member, input_context, step))
                )

        for step in range(1, rounds + 1):
            if async_stop.is_set():
                raise asyncio.CancelledError
            notify("running", step, "Collecting the swarm's outputs")
            input_contexts = [
                {
                    "context": copy.deepcopy(options["context"]),
                    "member_context": copy.deepcopy(member.get("context")),
                    "prior_outputs": copy.deepcopy(outputs),
                }
                for member in members
            ]
            selections = await _interruptible(
                asyncio.gather(
                    *[
                        choose(member, context, step)
                        for member, context in zip(members, input_contexts, strict=True)
                    ],
                    return_exceptions=True,
                ),
                async_stop,
            )
            errors = []
            for member, input_context, selected in zip(
                members, input_contexts, selections, strict=True
            ):
                if isinstance(selected, BaseException):
                    reason = _failure_reason(selected)
                    store.append(
                        run_id,
                        "capture_error",
                        **actor_fields(member, step, input_context),
                        reason=reason,
                        error_type=type(selected).__name__,
                        **(
                            {"validation_error": str(selected)}
                            if isinstance(selected, CaptureError)
                            else {}
                        ),
                    )
                    errors.append(reason)
                    continue
                decision = record_decision(member, step, input_context, selected)
                record_outcome(member, step, decision)
                outputs.append(
                    {
                        "event_id": decision["event_id"],
                        "agent_id": member["agent_id"],
                        "name": member["name"],
                        "step": step,
                        "output": copy.deepcopy(decision["output"]),
                    }
                )
            with store.connect() as db:
                ids = [
                    row[0]
                    for row in db.execute(
                        "SELECT event_id FROM events WHERE run_id=? AND round_num=? ORDER BY sequence",
                        (run_id, step),
                    )
                ]
            store.append(
                run_id,
                "round_manifest",
                platform=platform,
                round_num=step,
                participants=[member["agent_id"] for member in members],
                record_count=len(ids),
                records_digest=digest(ids),
                capture_complete=not errors,
            )
            write(
                "outputs.json",
                {"run_id": run_id, "context": options["context"], "outputs": outputs},
            )
            notify("waiting_for_finality", step, "Finalizing the step on local Solana")
            await publisher.flush(async_stop)
            if errors:
                raise CaptureError(
                    "Step capture failed: " + "; ".join(dict.fromkeys(errors))
                )

        synthesis_context = {
            "context": copy.deepcopy(options["context"]),
            "plan": plan,
            "members": members,
            "prior_outputs": copy.deepcopy(outputs),
        }
        notify("synthesizing", rounds, "Combining the swarm's results")
        try:
            selected = _parse_decision(
                await _interruptible(
                    request(
                        models["orchestrator"], _synthesis_prompt(synthesis_context)
                    ),
                    async_stop,
                )
            )
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 -- persist provider failures before stopping
            await failure(orchestrator, rounds + 1, synthesis_context, error)
        _, arguments, summary, final_output = selected
        final = record_decision(
            orchestrator,
            rounds + 1,
            synthesis_context,
            ("SYNTHESIZE", arguments, summary, final_output),
        )
        record_outcome(orchestrator, rounds + 1, final)
        write(
            "outputs.json",
            {
                "run_id": run_id,
                "context": options["context"],
                "outputs": outputs,
                "final_output": final_output,
                "final_decision_id": final["event_id"],
            },
        )
        record_ids = [record["event_id"] for record in store.iterate(run_id)]
        store.append(
            run_id,
            "run_manifest",
            platform=platform,
            outcome="completed",
            record_count=len(record_ids),
            records_digest=digest(record_ids),
            platform_rounds={platform: rounds},
            model_calls=model_calls,
        )
        notify("waiting_for_finality", rounds, "Finalizing the result and run manifest")
        await publisher.flush(async_stop)
        store.set_status(run_id, "completed")
        return {
            **store.status(run_id),
            "model_calls": model_calls,
            "outputs": len(outputs),
            "final_output": final_output,
        }
    except asyncio.CancelledError:
        if store and run_id:
            store.set_status(
                run_id,
                "interrupted",
                "Stopped by the operator; pending records remain recoverable",
            )
            return {
                **store.status(run_id),
                "status": "stopped",
                "model_calls": model_calls,
            }
        return {
            "status": "stopped",
            "simulation_id": directory.name,
            "model_calls": model_calls,
        }
    except BaseException as error:
        if store and run_id:
            store.set_status(
                run_id,
                "capture_failed",
                str(error)
                if isinstance(error, CaptureError)
                else "Run failed; inspect audit records and the configured provider",
            )
        if isinstance(error, (ValueError, CaptureError)):
            raise
        raise RuntimeError(
            "Run failed; check the provider configuration or local Solana status"
        ) from None
    finally:
        watcher.cancel()
        await asyncio.gather(watcher, return_exceptions=True)
        if model_client is not None:
            await model_client.close()
        await client.close()
        if store:
            store.close()
        lease.release()
