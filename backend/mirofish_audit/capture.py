"""Attach explicit decision metadata to OASIS tools without extra model calls."""

import copy
import json

from .reasoning import extract_reasoning
from .records import CaptureError, summary_fields, target_references

SUMMARY_PROPERTIES = {
    "decision_summary": {
        "type": "string",
        "minLength": 1,
        "description": "Concise high-level explanation of the selected action; do not provide private internal reasoning.",
    },
    "selection_reasons": {
        "type": "array",
        "minItems": 1,
        "items": {"type": "string", "minLength": 1},
        "description": "Main stated reasons for choosing this action.",
    },
    "salient_observations": {
        "type": "array",
        "items": {"type": "string", "minLength": 1},
        "description": "Relevant observed facts, uncertainties, or other important considerations; [] when none.",
    },
}


def outcome_fields(result):
    if not isinstance(result, dict):
        return {"success": True}
    allowed = ("success", "post_id", "new_post_id", "comment_id", "user_id", "content")
    return {
        "success": result.get("success", True),
        "result": {key: result[key] for key in allowed if key in result},
    }


class AgentCapture:
    def __init__(self, runtime, platform, agent_id, entity_uuid=None):
        self.runtime, self.platform, self.agent_id = runtime, platform, agent_id
        self.entity_uuid = entity_uuid
        self.round_num = -1
        self.seen = 0
        self.errors = []
        self.interview = None
        # Hash of the reasoning exposed with the latest model response, if any.
        self.reasoning = None
        self.said = []  # (round, text) of this agent's accepted posts and comments
        self.last_turn_round = None

    def observe_response(self, completion):
        """Keep exposed reasoning locally and remember its hash for this turn."""
        try:
            text, source = extract_reasoning(completion)
            if not text:
                self.reasoning = None
                return
            sha = self.runtime.store.save_reasoning(self.runtime.run_id, text, source)
            self.reasoning = {"reasoning_sha256": sha, "reasoning_source": source,
                              "reasoning_chars": len(text)}
        except Exception:  # never let capture of optional text break an agent turn
            self.reasoning = None

    def append(self, kind, **fields):
        try:
            return self.runtime.store.append(
                self.runtime.run_id,
                kind,
                platform=self.platform,
                round_num=self.round_num,
                agent_id=self.agent_id,
                entity_uuid=self.entity_uuid,
                **fields,
            )
        except Exception:
            # CAMEL converts tool exceptions into tool results. Keep a separate
            # sticky failure so its catch cannot conceal a missing audit event.
            self.errors.append("Audit persistence failed")
            raise

    def fail(self, reason):
        self.errors.append(reason)
        self.append("capture_error", reason=reason)

    async def action(self, name, args, invoke, *, supplied=False):
        try:
            if supplied:
                clean, summary = (
                    args,
                    {
                        "decision_summary": "System supplied action",
                        "selection_reasons": ["Configured simulation event"],
                        "salient_observations": [],
                    },
                )
            else:
                clean, summary = summary_fields(args)
        except CaptureError as exc:
            self.fail(str(exc))
            raise
        decision = self.append(
            "decision",
            action=name.upper(),
            action_args=clean,
            summary_source="system" if supplied else "model",
            source_references=target_references(self.platform, name, clean),
            **summary,
            **({} if supplied or not self.reasoning else self.reasoning),
        )
        self.seen += 1
        policy = getattr(self.runtime, "policy_reason", None)
        reason = policy(self, name, clean) if policy and not supplied else None
        if reason:
            # Refused: recorded as a decision with a failed outcome, never executed; the agent is told why
            self.append("outcome", decision_id=decision["event_id"], action=name.upper(), success=False,
                        result={"error": reason}, rejected=reason)
            return {"success": False, "error": reason}
        try:
            result = await invoke(**clean)
        except BaseException as exc:
            self.append(
                "outcome_unknown",
                decision_id=decision["event_id"],
                action=name.upper(),
                success=None,
                error_type=type(exc).__name__,
            )
            raise
        self.append(
            "outcome",
            decision_id=decision["event_id"],
            action=name.upper(),
            **outcome_fields(result),
        )
        note = getattr(self.runtime, "note_action", None)
        if note:
            note(self, name, clean, supplied)
        return result

    def install(self, agent, tool_factory=None):
        if tool_factory is None:
            from camel.toolkits import FunctionTool

            tool_factory = FunctionTool
        for original in list(agent.action_tools):
            name = original.get_function_name()
            schema = copy.deepcopy(original.get_openai_tool_schema())
            parameters = schema["function"]["parameters"]
            parameters.setdefault("properties", {}).update(
                copy.deepcopy(SUMMARY_PROPERTIES)
            )
            parameters["required"] = list(
                dict.fromkeys(parameters.get("required", []) + list(SUMMARY_PROPERTIES))
            )

            def wrap(tool, tool_name):
                async def invoke(**kwargs):
                    return await self.action(tool_name, kwargs, tool.async_call)

                invoke.__name__ = tool_name
                return invoke

            replacement = tool_factory(wrap(original, name), openai_tool_schema=schema)
            agent.add_tool(replacement)

        # CAMEL passes every raw ChatCompletion through this method, so exposed
        # reasoning (e.g. reasoning_content) can be read without touching the model.
        handle = getattr(agent, "_handle_batch_response", None)
        if handle is not None:
            def handle_response(response, *args, **kwargs):
                self.observe_response(response)
                return handle(response, *args, **kwargs)

            agent._handle_batch_response = handle_response

        manual = agent.perform_action_by_data

        async def perform_manual(func_name, *args, **kwargs):
            name = getattr(func_name, "value", func_name)

            async def invoke(**clean):
                return await manual(func_name, *args, **clean)

            return await self.action(name, kwargs, invoke, supplied=True)

        agent.perform_action_by_data = perform_manual
        if hasattr(agent, "perform_action_by_llm"):
            original_turn = agent.perform_action_by_llm
            import asyncio

            turn_lock = asyncio.Lock()

            async def perform_turn():
                # OASIS can submit multiple actions for one agent concurrently.
                # Serialize that agent's turns so one successful turn cannot
                # conceal a different turn that returned no decision.
                async with turn_lock:
                    before = self.seen
                    self.reasoning = None
                    result = await original_turn()
                    if self.seen == before:
                        self.fail("Model turn returned without any recorded decision")
                    self.last_turn_round = self.round_num
                    return result

            agent.perform_action_by_llm = perform_turn
        interview = agent.perform_interview
        get_response = agent._aget_model_response

        async def model_response(*args, **kwargs):
            card = getattr(self.runtime, "with_state_card", None)
            if card and self.interview is None:
                args, kwargs = card(self, args, kwargs)
            response = await get_response(*args, **kwargs)
            if self.interview is not None:
                try:
                    text = response.output_messages[0].content.strip()
                    if text.startswith("```json") and text.endswith("```"):
                        text = text[7:-3].strip()
                    data = json.loads(text)
                    answer = data.pop("answer")
                    if not isinstance(answer, str):
                        raise TypeError("answer must be text")
                    _, summary = summary_fields(data)
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    self.fail(
                        "Interview did not return the required answer and decision summary"
                    )
                    raise CaptureError(self.errors[-1]) from exc
                decision = self.append(
                    "decision", action="INTERVIEW", summary_source="model", **summary,
                    **(self.reasoning or {}),
                )
                self.interview["decision_id"] = decision["event_id"]
                self.seen += 1
                # Preserve OASIS's ordinary answer and trace format.
                response.output_messages[0].content = answer
            return response

        async def perform_interview(prompt):
            self.interview = {}
            instructions = (
                '\nReturn only a JSON object with "answer" (your reply), '
                '"decision_summary" (a concise high-level explanation), '
                '"selection_reasons" (a nonempty list of your main stated reasons), and '
                '"salient_observations" (a list of relevant facts or uncertainties). '
                "Do not provide private internal reasoning."
            )
            try:
                result = await interview(prompt + instructions)
                if not self.interview.get("decision_id"):
                    self.fail("Interview returned without a decision summary")
                    raise CaptureError(self.errors[-1])
                self.append(
                    "outcome",
                    action="INTERVIEW",
                    decision_id=self.interview["decision_id"],
                    **outcome_fields(result),
                )
                return result
            finally:
                self.interview = None

        agent._aget_model_response = model_response
        agent.perform_interview = perform_interview
