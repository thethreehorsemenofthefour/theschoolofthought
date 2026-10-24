#!/usr/bin/env bash
set -euo pipefail
task_project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
task_validator="${SOLANA_TEST_VALIDATOR_BIN:-$task_project_root/.local/tools/solana-release/bin/solana-test-validator}"
mkdir -p "$task_project_root/.local/tmp" "$task_project_root/.local/solana"
export TMPDIR="$task_project_root/.local/tmp"
export XDG_CACHE_HOME="$task_project_root/.local/cache"
if [[ ! -x "$task_validator" ]]; then
  echo "Install Agave locally with: python scripts/install_local_solana.py" >&2
  exit 1
fi
# The test validator's default blockstore limit (800k shreds) purges old slots within
# minutes, after which audit transactions can no longer be fetched and records cannot
# be verified. Agave 4.3.2 treats zero as immediate pruning; max-u64 keeps recorded history.
echo "$$" > "$task_project_root/.local/solana/validator.pid"
exec "$task_validator" --ledger "$task_project_root/.local/solana/ledger" \
  --config "$task_project_root/.local/solana/cli-config.yml" \
  --bind-address 127.0.0.1 --rpc-port 8899 \
  --limit-blockstore-size 18446744073709551615 "$@"
