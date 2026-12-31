# Basira session receipts · OmniMemEval PR 56

SAWM · 31 December 2026 · [Review request](https://github.com/MemTensor/OmniMemEval/pull/56#issuecomment-8250509125) · [Change](https://github.com/ulookme/OmniMemEval/commit/d0c1534d136454ddb06e3a091fac09c90b2f7c89) · [Regression tests](https://github.com/ulookme/OmniMemEval/blob/d0c1534d136454ddb06e3a091fac09c90b2f7c89/scripts/tests/unit/test_basira_client.py#L109-L143)

The adapter compares the accepted session total with the number of events produced by the SDK’s `prepare_document()`. It raises an error before polling jobs if the two totals differ.

| Synthetic input | Events sent per request | Accepted per receipt | Before | After |
|---|---|---|---|---|
| Two short messages | 2 | 1 | Returned normally | Error, zero job reads |
| One document of 65,537 characters including the speaker prefix | 2, 1 | 2, 1 | Completed | Completed, both jobs checked |
| Two requests with offsetting errors | 3, 2 | 2, 3 | Returned normally | Returned normally |

**Scope.** The offline replay used Basira Python SDK 1.3.1 with the HTTP transport and user mapping simulated. The SDK prepared the actual batches. No live credentials, cloud calls or benchmark scores were involved.

Across the [14 before](before.json) and [14 after](after.json) cases, the updated adapter accepted all eight valid sessions, rejected all four mismatched totals and still rejected the incomplete job. The offsetting errors in the last row have equal totals. Checking each HTTP receipt separately remains SDK work. These tests do not establish atomicity or rollback.

## Reproduce both runs

Use Python 3.11 in a fresh environment. Start in this directory. The downloads need internet access. Both replays run offline. The script checks the SDK and adapter hashes, the outgoing batch sizes, the job reads and the expected outcomes.

```bash
set -eu
shasum -a 256 -c SHA256SUMS
python -m pip install httpx==0.29.0 requests==2.34.2
git clone https://github.com/ulookme/OmniMemEval.git repo
git -C repo checkout --detach d0c1534d136454ddb06e3a091fac09c90b2f7c89
mkdir old sdk
git -C repo archive 581a961ad63fed1b9a48a88a6c7aacb2c042b909 scripts | tar -xf - -C old
curl -fsSL https://basira.sawm.io/static/sdk/1.3.1/basira_client.py -o sdk/basira_client.py
echo '42aeb5c5b770493e415b59e3066dc271bac3c7923f83f250bdb3a8bd0b126641  sdk/basira_client.py' | shasum -a 256 -c -
python -IB replay.py old/scripts sdk > before-new.json
python -IB replay.py repo/scripts sdk > after-new.json
diff -u before.json before-new.json
diff -u after.json after-new.json
```

## Local repository checks

The PR includes upstream `3de09b1`. All [five new regression cases](regressions.txt) passed. The full offline suite passed on [Python 3.11.14](tests-311.txt) and [Python 3.12.16](tests-312.txt) with 528 tests and 261 subtests each. [3.11 packages](versions-311.txt) · [3.12 packages](versions-312.txt). Relative links, Python and shell syntax, and whitespace checks passed.

```bash
cd repo
python -m pip install -r requirements-dev.txt
python -m pytest -q scripts/tests/unit/test_basira_client.py -k 'test_mismatched_event_total_fails_before_polling or test_long_document_split_across_requests'
python -m pytest -q
python scripts/check_doc_links.py
git diff --check 3de09b1b841eb89aa38837f2e5ece0886c605a4f...HEAD
```
