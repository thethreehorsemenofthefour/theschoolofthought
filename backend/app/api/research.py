"""Landing-page research API: grill the prompt, run deep research, return the brief.

POST /api/research/grill  {"prompt"}                   -> {"restated", "questions": [...]}
POST /api/research/start  {"prompt", "answers": [...]} -> {"task_id"}
GET  /api/research/<task_id>                           -> status, progress, live detail, result
POST /api/research/<task_id>/launched                  -> the brief went on to Step 1

Each job is also kept in uploads/research/<task_id>.json from the moment it starts, so
history lists it and a finished brief can be reopened after a restart.
"""

import json
import os
import re
import threading
from datetime import datetime

from flask import Blueprint, jsonify, request

from ..config import Config
from ..models.task import TaskManager, TaskStatus
from ..services.research_agent import ResearchRun, grill
from ..utils import model_profiles
from ..utils.llm_client import LLMClient
from ..utils.logger import get_logger

research_bp = Blueprint("research", __name__)
logger = get_logger("gitofthought.research.api")
MAX_PROMPT = 4000
_LOCK = threading.Lock()


# ── saved jobs

def research_dir() -> str:
    path = os.path.join(Config.UPLOAD_FOLDER, "research")
    os.makedirs(path, exist_ok=True)
    return path


def _path(task_id: str) -> str:
    return os.path.join(research_dir(), re.sub(r"[^A-Za-z0-9-]", "", task_id) + ".json")


def load_record(task_id: str) -> dict | None:
    try:
        with open(_path(task_id), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_record(task_id: str, **fields) -> dict:
    with _LOCK:
        record = load_record(task_id) or {"id": task_id}
        record.update(fields, updated_at=datetime.now().isoformat(timespec="seconds"))
        tmp = _path(task_id) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False)
        os.replace(tmp, _path(task_id))
    return record


def list_records() -> list[dict]:
    """Saved jobs without their (large) results."""
    out = []
    for name in os.listdir(research_dir()):
        if name.endswith(".json"):
            record = load_record(name[:-5])
            if record:
                out.append({k: v for k, v in record.items() if k != "result"})
    return out


def _saved_task(record: dict) -> dict:
    """A saved job in the same shape as a live task."""
    status, error = record.get("status"), record.get("error")
    if status == "running":  # the process that ran it is gone
        status, error = "failed", "The server restarted before this research finished. Start it again."
    return {"task_id": record["id"], "task_type": "research", "status": status,
            "progress": 100 if status == "completed" else record.get("progress", 0),
            "message": record.get("message", ""), "progress_detail": {}, "result": record.get("result"),
            "error": error, "created_at": record.get("created_at"), "updated_at": record.get("updated_at"),
            "metadata": {"prompt": record.get("prompt"), "answers": record.get("answers") or []}}


# ── routes

def _prompt():
    body = request.get_json(silent=True) or {}
    prompt = str(body.get("prompt") or "").strip()
    if len(prompt) < 12:
        return body, None, (jsonify({"success": False, "error": "Describe the decision in a sentence or two"}), 400)
    return body, prompt[:MAX_PROMPT], None


@research_bp.post("/grill")
def grill_prompt():
    _, prompt, error = _prompt()
    if error:
        return error
    try:
        return jsonify({"success": True, "data": grill(prompt, LLMClient(role="orchestrator"))})
    except Exception as exc:
        logger.error(f"Grill failed: {exc}")
        return jsonify({"success": False, "error": "Could not prepare questions; try again"}), 502


@research_bp.post("/start")
def start_research():
    body, prompt, error = _prompt()
    if error:
        return error
    answers = [{"question": str(a.get("question") or "")[:500], "answer": str(a.get("answer") or "")[:1500]}
               for a in (body.get("answers") or []) if isinstance(a, dict)][:8]
    tasks = TaskManager()
    task_id = tasks.create_task("research", metadata={"prompt": prompt, "answers": answers})
    save_record(task_id, prompt=prompt, answers=answers, status="running", progress=0,
                created_at=datetime.now().isoformat(timespec="seconds"), profile=model_profiles.active())

    def report(progress, message, detail):
        tasks.update_task(task_id, status=TaskStatus.PROCESSING, progress=progress, message=message,
                          progress_detail=dict(detail))
        try:
            save_record(task_id, progress=progress, message=message)
        except OSError as exc:
            logger.warning(f"Could not save research progress: {exc}")

    def work():
        try:
            result = ResearchRun(prompt, answers, LLMClient(role="orchestrator"), report,
                                 summarizer=LLMClient(role="summarizer")).run()
            save_record(task_id, status="completed", progress=100, result=result,
                        title=result["brief"].get("title"), stats=result.get("stats"),
                        roles=len(result["brief"].get("roles") or []))
            tasks.complete_task(task_id, result)
        except Exception as exc:
            logger.error(f"Research failed: {exc}")
            save_record(task_id, status="failed", error=str(exc))
            tasks.fail_task(task_id, str(exc))

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"success": True, "data": {"task_id": task_id}})


@research_bp.get("/<task_id>")
def research_status(task_id):
    task = TaskManager().get_task(task_id)
    if task and task.task_type == "research":
        return jsonify({"success": True, "data": task.to_dict()})
    record = load_record(task_id)
    if not record:
        return jsonify({"success": False, "error": "Unknown research task"}), 404
    return jsonify({"success": True, "data": _saved_task(record)})


@research_bp.post("/<task_id>/launched")
def research_launched(task_id):
    if not load_record(task_id):
        return jsonify({"success": False, "error": "Unknown research task"}), 404
    save_record(task_id, launched=True)
    return jsonify({"success": True})
