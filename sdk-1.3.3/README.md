# Basira Python SDK 1.3.3 · Batch receipts

SAWM · 31 December 2026 · [OmniMemEval PR 56](https://github.com/MemTensor/OmniMemEval/pull/56#issuecomment-8250509125) · [SDK download](https://basira.sawm.io/static/sdk/1.3.3/basira_client.py)

SHA-256 of `basira_client.py`

```text
a3d259418016c251c5fd32c2d3dbe775161467141298928b3d66a325025fc889
```

The Python SDK now checks each request’s `accepted_count` against the number of events actually sent, including manifests and fragments. A missing, non-integer or incorrect count raises `BasiraError` with code `batch_count_mismatch`. The client stops before sending the next batch. It cannot undo writes already accepted by the server.

## What changed

We reran the same 14 synthetic cases with the [PR adapter at d0c1534](https://github.com/ulookme/OmniMemEval/blob/d0c1534d136454ddb06e3a091fac09c90b2f7c89/scripts/client_factory/basira_client.py#L91-L114). Only the SDK version changed. Each column links to the recorded requests, simulated receipt counts, job reads and outcomes.

| Check | [1.3.1](1.3.1.json) | [1.3.2](1.3.2.json) | [1.3.3](1.3.3.json) |
|---|---:|---:|---:|
| Valid sessions completed | 8/8 | 8/8 | 8/8 |
| Miscounts detected | 4/5 | 4/5 | 5/5 |
| Incomplete job rejected | 1/1 | 1/1 | 1/1 |

The counterexample was two planned requests of three and two events with simulated receipts of two and three. The totals both equal five. With 1.3.3 the first receipt stops the upload. The second request is never sent and no job is polled. A valid document of 65,537 characters still completes in two requests of two and one events.

The [SDK-only replay](receipts.py) also checks missing counts, nulls, booleans, a float, a string, zero, negative and excess counts, errors on the first or second request, and fragmented uploads with or without an explicit key. [Recorded outcomes](receipts.json)

**Scope.** These are local client checks using the published SDKs, synthetic inputs and mocked HTTP. [Download checks](downloads.json) used the live public website. We downloaded each SDK again after release and reproduced the results from both hosts. There were no cloud memory writes or model calls. The PR’s pinned SDK and published benchmark results are unchanged.

## Reproduce

Run from the directory containing these files with Python 3.11 in a fresh virtual environment. The SDK-only check needs only HTTPX. The adapter also imports Requests. Downloads require internet access. Both replay scripts run offline.

```bash
set -eu
shasum -a 256 -c SHA256SUMS
python -m pip install httpx==0.29.0 requests==2.34.2
git clone https://github.com/ulookme/OmniMemEval.git repo
git -C repo checkout --detach d0c1534d136454ddb06e3a091fac09c90b2f7c89
for v in 1.3.1 1.3.2 1.3.3; do
  mkdir -p "$v"
  curl -fsSL "https://basira.sawm.io/static/sdk/$v/basira_client.py" -o "$v/basira_client.py"
  python -IB replay.py repo/scripts "$v" > "$v-new.json"
  diff -u "$v.json" "$v-new.json"
done
python -IB receipts.py 1.3.3 > receipts-new.json
diff -u receipts.json receipts-new.json
```

The scripts verify the module hashes before importing the SDK. [Checksums](SHA256SUMS) cover these public files. [Local test summaries](checks.txt) are separate from the reproducible HTTP simulations and from upstream CI.
