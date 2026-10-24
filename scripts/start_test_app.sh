#!/usr/bin/env bash
set -euo pipefail
task_project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$task_project_root"
source "$task_project_root/scripts/project_env.sh"
task_python="$task_project_root/.local/backend-venv/bin/python"
if [[ ! -x "$task_python" ]]; then
  echo "The project-local backend environment is missing. Provision it before starting the offline test suite." >&2
  exit 1
fi
"$task_python" - <<'PY'
import asyncio
from pathlib import Path
from mirofish_audit.local_model import ensure_local_model
from mirofish_audit.testing_app import Settings
from mirofish_audit.local_solana import ensure_local_solana

async def setup():
    await ensure_local_solana()
    root = Path.cwd()
    await ensure_local_model(Settings(root, root / '.local/test-app').read(), workspace=root)

asyncio.run(setup())
PY
exec "$task_python" -m mirofish_audit.testing_app "$@"
