"""Offline SDK 1.3.3 checks. No OmniMemEval dependency or service credentials."""
import hashlib
import json
import socket
import sys
from pathlib import Path
from unittest.mock import patch

import httpx

if not __debug__ or len(sys.argv) != 2:
    raise SystemExit("Run python -IB receipts.py <directory containing basira_client.py>")

sdk = Path(sys.argv[1]).resolve()
sha = hashlib.sha256((sdk / "basira_client.py").read_bytes()).hexdigest()
assert sha == "a3d259418016c251c5fd32c2d3dbe775161467141298928b3d66a325025fc889"
sys.path.insert(0, str(sdk))
from basira_client import BasiraClient, BasiraError

def run(name, events, size, counts, expected, *, key=None):
    observed = []

    def handler(req):
        assert req.method == "POST" and req.url.host == "offline.invalid"
        assert req.url.path.endswith("/events:batch")
        observed.append(len(json.loads(req.content)["events"]))
        i = len(observed) - 1
        receipt = {"job_id": f"job_{i+1:032x}", "status": "pending"}
        if counts[i] != "missing":
            receipt["accepted_count"] = counts[i]
        return httpx.Response(202, json=receipt)

    with httpx.Client(transport=httpx.MockTransport(handler), trust_env=False) as http:
        client = BasiraClient("test-space", "dummy", http_client=http,
                              base_url="https://offline.invalid", max_retries=1)
        try:
            receipts = client.events_batch(events, entity_id="ent_" + "1" * 32,
                                           batch_size=size, idempotency_key=key)
        except BasiraError as error:
            assert error.status == 502 and error.code == "batch_count_mismatch"
            result = error.code
        else:
            assert [r["accepted_count"] for r in receipts] == observed
            result = "ok"
    assert (observed, result) == expected, (name, observed, result)
    return dict(name=name, sent=observed, mock_counts=counts, outcome=result)


events = [dict(kind="document", content="test", event_id=f"id-{i}") for i in range(5)]
long_doc = [dict(kind="document", content="x" * 65_537, event_id="long-doc")]
with patch.object(socket.socket, "connect", side_effect=AssertionError("network not allowed")):
    cases = [run("invalid count", events[:1], 1, [value], ([1], "batch_count_mismatch"))
             for value in ("missing", None, True, False, 1.0, "1", 0, -1, 2)]
    cases.extend([
        run("partial", events[:2], 2, [1], ([2], "batch_count_mismatch")),
        run("offsetting", events, 3, [2, 3], ([3], "batch_count_mismatch")),
        run("second mismatch", events, 2, [2, 1, 1], ([2, 2], "batch_count_mismatch")),
        run("long document", long_doc, 2, [2, 1], ([2, 1], "ok")),
        run("long document with explicit upload key", long_doc, 2, [2, 2],
            ([2, 2], "ok"), key="demo-upload-0001"),
    ])
print(json.dumps(dict(sdk_sha256=sha, cases=cases), indent=2))
