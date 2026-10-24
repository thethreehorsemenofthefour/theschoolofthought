"""Shared deterministic Solana RPC fixture; never calls an external network."""

import base64
import json

import httpx
import pytest
from mirofish_audit.solana import AuditConfig, SolanaClient
from mirofish_audit.store import AuditStore
from solders.hash import Hash
from solders.keypair import Keypair
from solders.transaction import Transaction


class Chain:
    def __init__(self):
        self.transactions = {}
        self.finalize = True
        self.timeout_after_send = False
        self.history = True
        self.genesis = "test-genesis"
        self.height = 10
        self.first_available = 0
        self.calls = []

    async def handle(self, request):
        body = json.loads(request.content)
        method, params = body["method"], body["params"]
        self.calls.append(method)
        if method == "getGenesisHash":
            result = self.genesis
        elif method == "getAccountInfo":
            result = {"value": {"executable": True}}
        elif method == "getBalance":
            result = {"value": 1_000_000}
        elif method == "getLatestBlockhash":
            result = {
                "context": {"slot": 100},
                "value": {
                    "blockhash": str(Hash.new_unique()),
                    "lastValidBlockHeight": self.height + 10,
                },
            }
        elif method == "getSignatureStatuses":
            result = {
                "value": [
                    {
                        "confirmationStatus": "finalized"
                        if self.finalize
                        else "confirmed",
                        "slot": 100,
                        "err": None,
                    }
                    if s in self.transactions
                    else None
                    for s in params[0]
                ]
            }
        elif method == "getBlockHeight":
            result = self.height
        elif method == "getFirstAvailableBlock":
            result = self.first_available
        elif method == "sendTransaction":
            wire = base64.b64decode(params[0])
            tx = Transaction.from_bytes(wire)
            assert all(tx.verify_with_results())
            result = str(tx.signatures[0])
            self.transactions[result] = wire
            if self.timeout_after_send:
                self.timeout_after_send = False
                raise httpx.ReadTimeout("simulated ambiguous send")
        elif method == "getTransaction":
            result = (
                {
                    "transaction": [
                        base64.b64encode(self.transactions[params[0]]).decode(),
                        "base64",
                    ],
                    "meta": {"err": None},
                    "slot": 100,
                }
                if self.history
                else None
            )
        else:
            raise AssertionError(method)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": result})


@pytest.fixture
def network(tmp_path):
    key = Keypair()
    path = tmp_path / "payer.json"
    path.write_text(json.dumps(list(bytes(key))))
    chain = Chain()
    http = httpx.AsyncClient(transport=httpx.MockTransport(chain.handle))
    client = SolanaClient(AuditConfig(keypair_path=path, poll_seconds=0.001), http=http)
    store = AuditStore(tmp_path / "audit.sqlite3")
    run = store.create_run("sim-1", chain.genesis, str(key.pubkey()))
    return chain, client, store, run
