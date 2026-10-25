"""App settings the landing page changes: which model profile answers each role.

GET  /api/settings/models            -> active profile, every profile's roles, availability
POST /api/settings/models {"profile"} -> switch the profile (applies to the next model call)
"""

import os

from flask import Blueprint, jsonify, request

from ..utils import model_profiles, responses_client

settings_bp = Blueprint("settings", __name__)


def _view():
    profiles = model_profiles.profiles()
    available = {"gemini": bool(os.environ.get("GEMINI_API_KEY")), "better": responses_client.configured()}
    return {"active": model_profiles.active(),
            "profiles": [{"id": k, "label": v["label"], "description": v["description"], "available": available[k],
                          "roles": {role: {"model": m.split(":", 1)[-1], "effort": e} for role, (m, e) in v["roles"].items()}}
                         for k, v in profiles.items()]}


@settings_bp.get("/models")
def get_models():
    return jsonify({"success": True, "data": _view()})


@settings_bp.post("/models")
def set_models():
    name = str((request.get_json(silent=True) or {}).get("profile") or "")
    if name == "better" and not responses_client.configured():
        return jsonify({"success": False, "error": "Better models are not configured (BETTER_BASE_URL, BETTER_API_KEY)"}), 400
    try:
        model_profiles.set_active(name)
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    return jsonify({"success": True, "data": _view()})
