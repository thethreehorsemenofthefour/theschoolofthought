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
# The test validator's default ledger limit keeps only ~10k shreds (about ten minutes),
# after which audit transactions can no longer be fetched and records cannot be verified.
# 5M shreds keeps days of history in a few GB; set SOLANA_LEDGER_SHREDS to change it.
exec "$task_validator" --ledger "$task_project_root/.local/solana/ledger" \
  --config "$task_project_root/.local/solana/cli-config.yml" \
  --limit-ledger-size "${SOLANA_LEDGER_SHREDS:-5000000}" \
  --bind-address 127.0.0.1 --rpc-port 8899 "$@"
