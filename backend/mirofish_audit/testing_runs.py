"""Task-agnostic swarm tests with explicit summaries and local publication.

This harness has no graph service or embedding dependency. Demo mode is a
deterministic fixture; model mode makes one OpenAI-compatible request per actor
per round, including through Gemini's compatible endpoint.
"""

import asyncio
import copy
import ipaddress
import json
import threading
import uuid
from pathlib import Path
from urllib.parse import urlparse

from .lease import AuditLease
from .records import CaptureError, canonical, digest, summary_fields
from .solana import PROJECT_ROOT, AuditConfig, MemoPublisher, SolanaClient
from .store import AuditStore

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


def _failure_reason(error):
    if isinstance(error, (ValueError, TypeError, CaptureError)):
        return "Model decision could not be validated"
    return {
        400: "Provider rejected the request; check the model and its JSON support",
        401: "Provider authentication failed; check the API key",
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
    if options.get("mode") not in ("demo", "model"):
        raise ValueError("mode must be demo or model")
    if type(options.get("rounds")) is not int or options["rounds"] < 1:
        raise ValueError("rounds must be a positive integer")
    if "context" not in options:
        raise ValueError("Provide a context value, including null for an empty context")
    canonical(options["context"])
    members = options.get("members")
    if not isinstance(members, list) or not members:
        raise ValueError("Provide at least one member")
    for member in members:
        if (
            not isinstance(member, dict)
            or not isinstance(member.get("name"), str)
            or not member["name"].strip()
        ):
            raise ValueError("Each member needs a name")
        if not isinstance(member.get("persona", ""), str):
            raise TypeError("A member persona must be text")
        canonical(member.get("context"))


def _model_settings(settings):
    provider = settings.get("provider", "local")
    if provider not in ("gemini", "openai-compatible", "local"):
        raise ValueError("Unknown model provider")
    base_url = settings.get("llm_base_url") or (
        GEMINI_BASE_URL if provider == "gemini" else "http://127.0.0.1:11434/v1"
    )
    parsed = urlparse(base_url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("The model endpoint must be an HTTP(S) URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Put model credentials in the API key field, not the URL")
    if (
        not _local_host(parsed.hostname)
        and settings.get("allow_remote_llm") is not True
    ):
        raise ValueError("Enable remote model calls before using a hosted provider")
    if provider == "local" and not _local_host(parsed.hostname):
        raise ValueError("Local model mode requires a loopback endpoint")
    model = settings.get("llm_model", "").strip()
    if not model:
        raise ValueError("Enter the model name before starting a model test")
    key = settings.get("llm_api_key", "")
    if not _local_host(parsed.hostname) and not key:
        raise ValueError("Enter your provider API key before starting a model test")
    return base_url, model, key or "local"


def _parse_decision(value):
    if isinstance(value, str):
        value = value.strip()
        if value.startswith("```json") and value.endswith("```"):
            value = value[7:-3].strip()
        value = json.loads(value)
    if not isinstance(value, dict):
        raise CaptureError("A decision must be a JSON object")
    if "output" not in value:
        raise CaptureError("A decision must include an output value")
    canonical(value["output"])
    action = value.get("action")
    if action is None:
        action = "RESPOND"
    if not isinstance(action, str):
        raise CaptureError("An action label must be text")
    arguments = value.get("action_args", {})
    if not isinstance(arguments, dict):
        raise CaptureError("action_args must be an object")
    canonical(arguments)
    _, summary = summary_fields(
        {
            key: value.get(key)
            for key in ("decision_summary", "selection_reasons", "salient_observations")
        }
    )
    return action, arguments, summary, value["output"]


def _demo_decision(member, step, input_context):
    return {
        "output": {
            "fixture": True,
            "member": member["name"],
            "step": step,
            "context": copy.deepcopy(input_context["context"]),
            "member_context": copy.deepcopy(input_context["member_context"]),
            "prior_output_count": len(input_context["prior_outputs"]),
        },
        "decision_summary": f"Return a deterministic context fixture for {member['name']} at step {step}",
        "selection_reasons": [
            "Echo the supplied arbitrary JSON context without imposing a task domain",
            "Include the current member, step, and number of earlier outputs for inspection",
        ],
        "salient_observations": [
            f"There are {len(input_context['prior_outputs'])} outputs from earlier steps",
            "This is labelled demo data, not output from an AI model",
        ],
    }


def _prompt(member, input_context, step):
    return [
        {
            "role": "system",
            "content": (
                "You are a member of a task-agnostic swarm. Work on the supplied context and return a JSON object. "
                "Provide a concise explicit explanation, main stated reasons, and salient observations. "
                "Do not provide private internal reasoning or an internal chain-of-thought transcript. "
                "Required fields: output (any JSON value, including text, object, array, scalar, or null), "
                "decision_summary, selection_reasons (nonempty string list), and salient_observations "
                "(string list, may be empty). Optional fields: action (any descriptive text label, default RESPOND), "
                "and action_args (an object, default {}). An action label describes your output; it does not execute a tool. "
                "Use your persona, the original context, your individual context, and all earlier outputs provided."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "name": member["name"],
                    "persona": member.get("persona", ""),
                    "step": step,
                    "input_context": input_context,
                },
                ensure_ascii=False,
            ),
        },
    ]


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
    """Run a controlled swarm test and return only after its final checkpoint.

    ``progress`` receives non-secret state dictionaries. ``stop`` can be set by
    the HTTP application's worker manager without sharing an asyncio loop.
    """
    _validate_options(options)
    model_settings = _model_settings(settings) if options["mode"] == "model" else None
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
    async_stop = asyncio.Event()
    members = [
        {
            **member,
            "persona": member.get("persona", ""),
            "agent_id": index,
            "entity_uuid": str(uuid.uuid4()),
        }
        for index, member in enumerate(options["members"])
    ]
    scenario = {
        "schema_version": 1,
        "simulation_id": directory.name,
        **options,
        "members": members,
        "model_provider": settings.get("provider")
        if options["mode"] == "model"
        else None,
        "model_name": settings.get("llm_model") if options["mode"] == "model" else None,
    }
    store = None
    run_id = None
    model_client = None
    model_calls = 0
    platform = "swarm"
    lease = AuditLease(directory / "audit/audit.producer.lock")

    async def watch_stop():
        while not stop.is_set():
            await asyncio.sleep(0.1)
        async_stop.set()

    watcher = asyncio.create_task(watch_stop())

    def notify(status, round_num, message):
        progress(
            {
                "status": status,
                "round": round_num,
                "total_rounds": options["rounds"],
                "run_id": run_id,
                "message": message,
                "model_calls": model_calls,
            }
        )

    try:
        lease.acquire()
        if stop.is_set():
            return {
                "status": "stopped",
                "simulation_id": directory.name,
                "model_calls": 0,
            }
        (directory / "scenario.json").write_text(
            json.dumps(scenario, ensure_ascii=False, indent=2)
        )
        (directory / "profiles.json").write_text(
            json.dumps(members, ensure_ascii=False, indent=2)
        )
        (directory / "simulation_config.json").write_text(
            json.dumps(
                {
                    "simulation_id": directory.name,
                    "time_config": {"total_rounds": options["rounds"]},
                    "agent_configs": [
                        {**member, "entity_name": member["name"]} for member in members
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        notify("running", 0, "Checking the local Solana signer and ledger")
        genesis, signer = await _interruptible(client.preflight(), async_stop)
        store = AuditStore(directory / "audit/audit.sqlite3")
        run_id = store.create_run(directory.name, genesis, signer)
        scenario["run_id"] = run_id
        (directory / "scenario.json").write_text(
            json.dumps(scenario, ensure_ascii=False, indent=2)
        )
        store.append(
            run_id,
            "run_start",
            simulation_id=directory.name,
            context=options["context"],
            mode=options["mode"],
            platform=platform,
            genesis_hash=genesis,
            signer=signer,
            agents=members,
            total_rounds=options["rounds"],
            summary_source="fixture" if options["mode"] == "demo" else "model",
        )
        publisher = MemoPublisher(store, run_id, client)
        outputs = []
        if model_settings:
            import httpx
            from openai import AsyncOpenAI

            endpoint, model_name, api_key = model_settings
            model_client = AsyncOpenAI(
                api_key=api_key,
                base_url=endpoint,
                timeout=60,
                max_retries=0,
                http_client=httpx.AsyncClient(trust_env=False),
            )
        concurrency = asyncio.Semaphore(4)

        async def choose(member, input_context, step):
            nonlocal model_calls
            async with concurrency:
                if async_stop.is_set():
                    raise asyncio.CancelledError
                if options["mode"] == "demo":
                    raw = _demo_decision(member, step, input_context)
                else:
                    model_calls += 1
                    response = await model_client.chat.completions.create(
                        model=model_name,
                        messages=_prompt(member, input_context, step),
                        response_format={"type": "json_object"},
                    )
                    raw = response.choices[0].message.content
                return _parse_decision(raw)

        for round_num in range(1, options["rounds"] + 1):
            if async_stop.is_set():
                raise asyncio.CancelledError
            notify(
                "running", round_num, "Collecting one decision from each swarm member"
            )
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
                        choose(member, context, round_num)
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
                common = {
                    "platform": platform,
                    "round_num": round_num,
                    "agent_id": member["agent_id"],
                    "entity_uuid": member["entity_uuid"],
                    "agent_name": member["name"],
                    "input_context": input_context,
                    "context_parent_ids": [
                        output["event_id"] for output in input_context["prior_outputs"]
                    ],
                }
                if isinstance(selected, BaseException):
                    reason = _failure_reason(selected)
                    store.append(
                        run_id,
                        "capture_error",
                        **common,
                        reason=reason,
                        error_type=type(selected).__name__,
                    )
                    errors.append(reason)
                    continue
                action, arguments, summary, output = selected
                decision = store.append(
                    run_id,
                    "decision",
                    **common,
                    action=action,
                    action_args=arguments,
                    output=output,
                    **summary,
                    summary_source="fixture" if options["mode"] == "demo" else "model",
                )
                store.append(
                    run_id,
                    "outcome",
                    platform=platform,
                    round_num=round_num,
                    agent_id=member["agent_id"],
                    entity_uuid=member["entity_uuid"],
                    agent_name=member["name"],
                    action=action,
                    decision_id=decision["event_id"],
                    success=True,
                    result={"output": output},
                )
                outputs.append(
                    {
                        "event_id": decision["event_id"],
                        "agent_id": member["agent_id"],
                        "name": member["name"],
                        "step": round_num,
                        "output": copy.deepcopy(output),
                    }
                )
            with store.connect() as db:
                ids = [
                    row[0]
                    for row in db.execute(
                        "SELECT event_id FROM events WHERE run_id=? AND round_num=? ORDER BY sequence",
                        (run_id, round_num),
                    )
                ]
            store.append(
                run_id,
                "round_manifest",
                platform=platform,
                round_num=round_num,
                participants=[member["agent_id"] for member in members],
                record_count=len(ids),
                records_digest=digest(ids),
                capture_complete=not errors,
            )
            (directory / "outputs.json").write_text(
                json.dumps(
                    {
                        "run_id": run_id,
                        "context": options["context"],
                        "outputs": outputs,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            notify(
                "waiting_for_finality",
                round_num,
                "Waiting for all round records to finalize on local Solana",
            )
            await publisher.flush(async_stop)
            if errors:
                raise CaptureError(
                    "Round capture failed: " + "; ".join(dict.fromkeys(errors))
                )
        record_ids = [record["event_id"] for record in store.iterate(run_id)]
        store.append(
            run_id,
            "run_manifest",
            platform=platform,
            outcome="completed",
            record_count=len(record_ids),
            records_digest=digest(record_ids),
            platform_rounds={platform: options["rounds"]},
            model_calls=model_calls,
        )
        notify("waiting_for_finality", options["rounds"], "Finalizing the run manifest")
        await publisher.flush(async_stop)
        store.set_status(run_id, "completed")
        return {
            **store.status(run_id),
            "model_calls": model_calls,
            "outputs": len(outputs),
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
    except BaseException as exc:
        if store and run_id:
            store.set_status(
                run_id,
                "capture_failed",
                str(exc)
                if isinstance(exc, CaptureError)
                else "Test run failed; inspect audit records and the configured provider",
            )
        # Do not expose a provider's raw exception text; it may echo credentials.
        if isinstance(exc, (ValueError, CaptureError)):
            raise
        raise RuntimeError(
            "Test run failed; check the provider configuration or local Solana status"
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
