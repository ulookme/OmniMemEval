"""OmniMemEval PR 56. Run locally with the pinned SDK and simulated HTTP."""
import hashlib
import json
import socket
import sys
from pathlib import Path
from unittest.mock import patch

import httpx

if not __debug__ or len(sys.argv) != 3:
    raise SystemExit("Run python -IB replay.py <scripts directory> <SDK directory>")

scripts, sdk = (Path(arg).resolve() for arg in sys.argv[1:])
sdk_sha = hashlib.sha256((sdk / "basira_client.py").read_bytes()).hexdigest()
adapter_sha = hashlib.sha256((scripts / "client_factory/basira_client.py").read_bytes()).hexdigest()
assert sdk_sha == "42aeb5c5b770493e415b59e3066dc271bac3c7923f83f250bdb3a8bd0b126641"
revision = {
    "fb0e0f20a926971b3e98b7b90c475f10118e45a3b4e9b72b892ef3d2475a71a3": "before",
    "2c7fa3369015a916043b1f1c9abc8520419fc303a9de1373059a8f51ec332799": "after",
}[adapter_sha]
sys.path[:0] = [str(sdk), str(scripts)]
from basira_client import BasiraClient as SDK
from client_factory.basira_client import BasiraClient as Adapter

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
        except RuntimeError as err:
            outcome = str(err)
        else:
            outcome = "ok"

    assert sent == wanted, (name, sent, wanted)
    assert accepted == [n + skew.get(i, 0) for i, n in enumerate(wanted)]
    if revision == "after" and sum(sent) != sum(accepted):
        assert outcome == "Basira batch count mismatch" and polled == []
    elif bad_job:
        assert outcome == "Basira ingestion did not complete for this user"
    else:
        assert outcome == "ok" and polled == accepted
    return dict(case=name, turns=len(texts), sent=sent, accepted=accepted,
                completion_reads=polled, result=outcome)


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

print(json.dumps(dict(revision=revision, adapter_sha256=adapter_sha, sdk_sha256=sdk_sha,
                      scope="Offline SDK with mock HTTP and synthetic entity", cases=records),
                 indent=2))
