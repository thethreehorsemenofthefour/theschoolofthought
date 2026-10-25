"""Everything started on this machine, newest first: research briefs, projects, simulations.

GET /api/history?limit=60 -> [{"kind": "research" | "project" | "simulation", ...}]

A project shows up as soon as it exists (graph still building, or failed); once it has a
simulation the simulation entry stands for it. A brief stays listed until it is launched.
"""

import os
import re

from flask import Blueprint, jsonify, request

from ..models.project import ProjectManager
from ..services.simulation_manager import SimulationManager
from ..services.simulation_runner import SimulationRunner
from ..utils.logger import get_logger
from . import research
from .simulation import simulation_history_item

history_bp = Blueprint("history", __name__)
logger = get_logger("gitofthought.history")


def _value(status):
    return getattr(status, "value", status)


def _title(project) -> str | None:
    """The project's name, or the first heading of its brief when it was never named."""
    if project is None:
        return None
    if project.name and project.name.strip().lower() not in ("unnamed project", "untitled"):
        return project.name
    text_path = os.path.join(ProjectManager.PROJECTS_DIR, project.project_id, "extracted_text.txt")
    try:
        with open(text_path, encoding="utf-8", errors="replace") as fh:
            m = re.search(r"^#\s*(?:Market brief:\s*)?(.+)$", fh.read(800), re.M)
        if m:
            return m.group(1).strip()[:120]
    except OSError:
        pass
    for f in project.files or []:  # e.g. "london-datacenter-site-decision-brief.md"
        stem = re.sub(r"(-brief)?\.(md|txt|pdf)$", "", f.get("filename") or "", flags=re.I)
        if stem:
            words = re.sub(r"[-_]+", " ", stem).strip()
            return words[:1].upper() + words[1:]
    return None


@history_bp.get("")
def history():
    limit = request.args.get("limit", 60, type=int)
    items, with_simulation = [], set()

    manager = SimulationManager()
    for sim in manager.list_simulations():
        try:
            item = simulation_history_item(manager, sim)
        except Exception as exc:  # one broken folder must not hide the rest
            logger.warning(f"Skipping {sim.simulation_id} in history: {exc}")
            continue
        project = ProjectManager.get_project(sim.project_id)
        run = SimulationRunner.get_run_state(sim.simulation_id)
        started = getattr(run, "started_at", None) if run else None
        item.update(kind="simulation", title=_title(project),
                    sort_at=max(filter(None, [sim.created_at, sim.updated_at, started]), default=""))
        items.append(item)
        with_simulation.add(sim.project_id)

    for project in ProjectManager.list_projects(limit=None):
        if project.project_id in with_simulation:
            continue
        items.append({
            "kind": "project", "project_id": project.project_id, "title": _title(project),
            "status": _value(project.status), "simulation_requirement": project.simulation_requirement or "",
            "files": [{"filename": f.get("filename", "file")} for f in (project.files or [])[:3]],
            "error": getattr(project, "error", None),
            "created_at": project.created_at, "sort_at": project.updated_at or project.created_at,
        })

    for record in research.list_records():
        if record.get("launched"):
            continue
        status = record.get("status")
        if status == "running" and not _live(record["id"]):
            status = "interrupted"
        items.append({
            "kind": "research", "research_id": record["id"], "title": record.get("title"),
            "prompt": record.get("prompt", ""), "status": status, "progress": record.get("progress", 0),
            "message": record.get("message"), "stats": record.get("stats"), "roles": record.get("roles"),
            "profile": record.get("profile"), "created_at": record.get("created_at"),
            "sort_at": record.get("updated_at") or record.get("created_at") or "",
        })

    items.sort(key=lambda x: str(x.get("sort_at") or ""), reverse=True)
    return jsonify({"success": True, "data": items[:limit], "count": len(items)})


def _live(task_id: str) -> bool:
    from ..models.task import TaskManager
    task = TaskManager().get_task(task_id)
    return bool(task and task.status.value in ("pending", "processing"))
