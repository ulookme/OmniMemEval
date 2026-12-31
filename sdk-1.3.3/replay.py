"""Replay PR 56 with Basira Python SDKs, synthetic messages and mock HTTP."""
import hashlib
import json
import socket
import sys
from pathlib import Path
from unittest.mock import patch

import httpx

if not __debug__ or len(sys.argv) != 3:
    raise SystemExit("Run python -IB replay.py <OmniMemEval scripts directory> <SDK directory>")

scripts, sdk = (Path(arg).resolve() for arg in sys.argv[1:])
sdk_sha = hashlib.sha256((sdk / "basira_client.py").read_bytes()).hexdigest()
adapter_sha = hashlib.sha256((scripts / "client_factory/basira_client.py").read_bytes()).hexdigest()
assert adapter_sha == "2c7fa3369015a916043b1f1c9abc8520419fc303a9de1373059a8f51ec332799"
version = {
    "42aeb5c5b770493e415b59e3066dc271bac3c7923f83f250bdb3a8bd0b126641": "1.3.1",
    "2f3a7b43e2ae6633bd3cfd7d26aa344c0a89caf38bf14c5d51ac587cd98b6920": "1.3.2",
    "a3d259418016c251c5fd32c2d3dbe775161467141298928b3d66a325025fc889": "1.3.3",
}[sdk_sha]
sys.path[:0] = [str(sdk), str(scripts)]
from basira_client import BasiraClient as SDK, BasiraError, __version__
from client_factory.basira_client import BasiraClient as Adapter

assert __version__ == version
eid = "ent_" + "1" * 32


def run(name, texts, batch_size, skew, wanted, *, bad_job=False):
    sent, accepted, jobs, polled = [], [], {}, []

    def handler(request):
        assert request.url.host == "offline.invalid"
        if request.method == "POST" and request.url.path.endswith("/events:batch"):
            data = json.loads(request.content)
            assert data["entity_id"] == eid
            n = len(data["events"])
            count = n + skew.get(len(sent), 0)
            sent.append(n)
            accepted.append(count)
            key = f"job_{len(sent):032x}"
            receipt = dict(entity_id=eid, job_id=key, accepted_count=count)
            jobs[key] = dict(receipt, status="completed", completed_count=count - int(bad_job))
            return httpx.Response(202, json=dict(receipt, status="pending"))
        assert request.method == "GET" and "/jobs/" in request.url.path
        job = jobs[request.url.path.rsplit("/", 1)[-1]]
        polled.append(job["completed_count"])
        return httpx.Response(200, json=job)

    with httpx.Client(transport=httpx.MockTransport(handler), trust_env=False) as http:
        adapter = Adapter.__new__(Adapter)
        adapter.api = SDK("test-space", "dummy", http_client=http,
                          base_url="https://offline.invalid", max_retries=0)
        adapter.entity_id = lambda user, create: eid
        try:
            adapter.add([{"role": "user", "content": t} for t in texts], "alice",
                        session_key="s", batch_size=batch_size)
        except BasiraError as err:
            assert err.status == 502 and err.code == "batch_count_mismatch"
            outcome = err.code
        except RuntimeError as err:
            outcome = str(err)
        else:
            outcome = "ok"

    reported = [n + skew.get(i, 0) for i, n in enumerate(wanted)]
    if version == "1.3.3" and skew:
        stop = min(skew) + 1
        assert sent == wanted[:stop] and accepted == reported[:stop]
        assert outcome == "batch_count_mismatch" and polled == []
    else:
        assert sent == wanted and accepted == reported
        if sum(sent) != sum(accepted):
            assert outcome == "Basira batch count mismatch" and polled == []
        elif bad_job:
            assert outcome == "Basira ingestion did not complete for this user"
        else:
            assert outcome == "ok" and polled == accepted
    return dict(case=name, turns=len(texts), planned=wanted, planned_receipts=reported,
                sent=sent, accepted=accepted, completion_reads=polled, result=outcome)


short = ["Friday", "Monday"]
# add() prepends "user: " (six characters) before calling the SDK.
cases = [
    ("complete", short, 100, {}, [2]),
    ("partial", short, 100, {0: -1}, [2]),
    ("overcount", short, 100, {0: 1}, [2]),
    ("two requests", short, 1, {}, [1, 1]),
    ("turn at limit", ["x" * 65530], 100, {}, [1]),
    ("fragmented", ["x" * 65531], 100, {}, [3]),
    ("long across requests", ["x" * 65531], 2, {}, [2, 1]),
    ("fragmented partial", ["x" * 65531], 100, {0: -1}, [3]),
    ("mixed", ["y" * 70000, "Monday"], 2, {}, [2, 2]),
    ("mixed later partial", ["y" * 70000, "Monday"], 2, {1: -1}, [2, 2]),
    ("byte split", ["é" * 62000] * 17, 100, {}, [16, 1]),
    ("101 turns", ["x"] * 101, 100, {}, [100, 1]),
    ("offsetting miscounts", short + short + ["May"], 3, {0: -1, 1: 1}, [3, 2]),
]
with patch.object(socket.socket, "connect", side_effect=AssertionError("network not allowed")):
    records = [run(*c) for c in cases]
    records.append(run("incomplete job", short, 100, {}, [2], bad_job=True))

print(json.dumps(dict(adapter_sha256=adapter_sha, sdk_sha256=sdk_sha, sdk_version=version,
                      scope="Offline SDK with mock HTTP and synthetic entity", cases=records),
                 indent=2))
