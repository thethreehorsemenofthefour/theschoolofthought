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
import subprocess
import time
from pathlib import Path

import httpx

from mirofish_audit.cli import keygen
from mirofish_audit.solana import PROJECT_ROOT, AuditConfig, SolanaClient

async def setup():
    async with httpx.AsyncClient(timeout=1, trust_env=False) as probe:
        async def ready():
            try:
                response = await probe.post('http://127.0.0.1:8899', json={
                    'jsonrpc': '2.0', 'id': 1, 'method': 'getGenesisHash', 'params': []})
                return response.is_success and bool(response.json().get('result'))
            except (httpx.HTTPError, ValueError):
                return False
        if not await ready():
            binary = PROJECT_ROOT / '.local/tools/solana-release/bin/solana-test-validator'
            if not binary.exists():
                raise SystemExit('The local Solana validator binary is missing. No software will be downloaded automatically.')
            log = PROJECT_ROOT / '.local/solana/validator-test-app.log'
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open('a') as output:
                subprocess.Popen(['bash', str(PROJECT_ROOT / 'scripts/start_local_solana.sh'), '--quiet'],
                                 cwd=PROJECT_ROOT, stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
            deadline = time.monotonic() + 60
            while not await ready():
                if time.monotonic() > deadline:
                    raise SystemExit(f'Local Solana did not start; inspect {log}')
                await asyncio.sleep(.5)
    config = AuditConfig()
    if not config.keypair_path.exists():
        keygen(config.keypair_path)
    client = SolanaClient(config)
    try:
        signer = str(client.keypair.pubkey())
        balance = await client.rpc('getBalance', [signer, {'commitment': 'finalized'}])
        if balance['value'] < 5_000_000:
            signature = await client.rpc('requestAirdrop', [signer, 1_000_000_000])
            deadline = time.monotonic() + 60
            while True:
                status = (await client.rpc('getSignatureStatuses', [[signature], {'searchTransactionHistory': True}]))['value'][0]
                if status and status.get('confirmationStatus') == 'finalized':
                    if status.get('err') is not None:
                        raise SystemExit('The local faucet transaction failed')
                    break
                if time.monotonic() > deadline:
                    raise SystemExit('Local faucet funding has not finalized yet; try again shortly')
                await asyncio.sleep(1)
        await client.preflight()
    finally:
        await client.close()

asyncio.run(setup())
PY
exec "$task_python" -m mirofish_audit.testing_app "$@"
