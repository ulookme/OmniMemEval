# Basira Cloud 366 · Hosted two-user check

**2026-12-31 07:10:10–07:14:47 UTC** · Run by SAWM on the [public Data API v1](https://basira.sawm.io/openapi.json) with OmniMemEval's proposed Basira adapter.

All eight runs completed. The seven adaptive runs returned the expected marker in **49 of 49 reads**, including 49 at rank one. The fixed-limit control returned **7 of 7**. The access checks after deletion are counted separately.

| Mode | Runs | Expected values found | Deleted A denied | Verified deletion receipts |
| --- | ---: | ---: | ---: | ---: |
| Adaptive, default connections | 4 | 28/28 | 4/4 | 8/8 |
| Adaptive, HTTP `Connection: close` | 3 | 21/21 | 3/3 | 6/6 |
| Fixed, `limit=5` | 1 | 7/7 | 1/1 | 2/2 |

## What the clients received

| Step | A | B |
| --- | --- | --- |
| Add one ordinary message per user, same session key | ORCHID92 | MAPLE73 |
| Write the same fact key, `dispatch.code` | AMBER17 | COBALT86 |
| Explicitly revise A and read both users | JADE42 | COBALT86 |
| Delete A and read both users | HTTP 403 | COBALT86 |

No stale or foreign test marker appeared. Both entities were deleted in every run, leaving no local user mappings. A deletion receipt documents the API response. It does not independently audit backups.

## Scope and reproduction

Each run used a fresh pair of entities in one disposable space under one service principal. This tests separation of those entities and an explicit revision. Cross-account access and automatic change detection were outside scope. SAWM conducted the checks without an answer model, judge or benchmark scoring.

The service release comes from SAWM deployment records. The calls used Python 3.11.14, httpx 0.29.0 and the public SDK 1.3.1. The adapter waited for ordinary ingestion jobs to finish. It added no delay after the code writes. Every adaptive request sent `depth="adaptive"` without `limit` or `max_depth`. No missing value was retried. The API reported a depth cap of 320. All 495 offline tests passed on Python 3.11 and 3.12, including 39 focused Basira tests.

[Redacted observations](evidence.json) · [Offline verification](verify.py) · [Optional live rerun](reproduce.py)

Run these commands in the evidence directory to verify file integrity and recount the observations without API access.

```sh
shasum -a 256 -c SHA256SUMS
python3 -B verify.py
```

For an independent run, apply the supplied adapter patch at [OmniMemEval dc5acd3c](https://github.com/MemTensor/OmniMemEval/tree/dc5acd3c138eeeff60c7c871904baec1730477d7). Follow `docs/user_memory/basira.md` and export your own disposable space settings. Run `python /path/to/reproduce.py --live` from the checkout. This uses credits and creates and deletes 16 test entities.

The JSON contains synthetic markers by rank, status codes, UTC receipt times and SHA-256 digests. The digests allow comparison with private source files. They cannot independently authenticate the service or verify unseen response bodies.
