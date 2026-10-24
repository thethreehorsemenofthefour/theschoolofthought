#!/usr/bin/env bash
set -euo pipefail
task_project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$task_project_root"
source "$task_project_root/scripts/project_env.sh"
exec "$task_project_root/.local/backend-venv/bin/python" - <<'PY'
import asyncio
import json
from mirofish_audit.local_model import MANAGED_BASE_URL, ensure_local_model

result = asyncio.run(ensure_local_model({"provider": "local", "llm_base_url": MANAGED_BASE_URL}))
print(json.dumps(result))
PY
