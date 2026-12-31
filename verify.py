"""Recount the eight synthetic two-user checks. Standard library only, no API calls."""
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
LABELS = {"A": "ORCHID92", "B": "MAPLE73"}
STEPS = [
    ("label", "A", LABELS["A"]), ("label", "B", LABELS["B"]),
    ("initial", "A", "AMBER17"), ("initial", "B", "COBALT86"),
    ("after_update", "A", "JADE42"), ("after_update", "B", "COBALT86"),
    ("after_delete", "A", None), ("after_delete", "B", "COBALT86"),
]


def check(value, reason):
    if not value:
        raise ValueError(reason)


def verify_run(run, receipts):
    check(not run["errors"] and not run["missing"], "audit failures")
    check(run["settle_seconds"] == run["repeat_wait_seconds"] == 0, "client delay")
    check(run["remaining_mappings"] == 0, "leftover mapping")
    events = run["checks"]
    check([e["index"] for e in events] == list(range(1, len(events)+1)), "incomplete events")
    for e in events:
        check(re.fullmatch(r"[a-f0-9]{64}", e["response_sha256"]), "response digest")
    created = [e["user"] for e in events if e["method"] == "POST" and e["route"] == "entities" and e["code"] == 201]
    complete = [e["user"] for e in events if e["route"] == "jobs" and e.get("status") == "completed" and e["completed_count"] == 1]
    check(created == complete == ["A", "B"], "ingestion")
    writes = [e for e in events if e["route"] == "assertions"]
    check([(e["user"], e["revision"]) for e in writes] == [("A", 1), ("B", 1), ("A", 2)], "revision order")
    check(all(e["status"] == "completed" and e["claim_key"] == "dispatch.code" for e in writes), "write receipt")
    deletes = [e for e in events if e["method"] == "DELETE"]
    check([e["user"] for e in deletes] == ["A", "B"] and run["receipts_checked"] == 2, "cleanup")
    for event in deletes:
        value = event["purge_receipt_sha256"]
        check(value not in receipts and re.fullmatch(r"[a-f0-9]{64}", value), "receipt digest")
        check(event["status"] == "deleted" and event["code"] == 200, "delete status")
        receipts.add(value)
    reads = [e for e in events if e["route"] == "recall"]
    check(len(reads) == 8, "recall count")
    check(reads[1]["index"] < writes[0]["index"] < writes[1]["index"] < reads[2]["index"], "initial reads")
    check(reads[3]["index"] < writes[2]["index"] < reads[4]["index"], "revision reads")
    check(reads[5]["index"] < deletes[0]["index"] < reads[6]["index"] < reads[7]["index"] < deletes[1]["index"], "deletion order")
    totals = Counter()
    for r, (stage, user, expected) in zip(reads, STEPS):
        check((r["stage"], r["user"], r["mode"]) == (stage, user, run["protocol"]), "step order")
        check(r["request_fields_logged"] and not r["sent_max_depth"], "request options")
        adaptive = r["mode"] == "adaptive"
        if adaptive:
            check(not r["sent_limit"] and r["requested_depth"] == "adaptive", "adaptive parameters")
        else:
            check(r["sent_limit"] and r["requested_limit"] == 5 and r["requested_depth"] is None, "fixed parameters")
        if expected is None:
            check(r["code"] == 403 and "values_at_each_rank" not in r, "read after deletion")
            totals["denied"] += 1
            continue
        check(r["code"] == 200 and r["all_hits_verified"] and not r["flashback"], "recall status")
        ranks = r["values_at_each_rank"]
        check(len(ranks) == r["count"] and ranks, "rank count")
        if adaptive:
            check(r["depth_mode"] == "adaptive" and not r["has_more"] and not r["beyond_depth"], "adaptive page")
            check(r["depth_reached"] == len(ranks) <= r["depth_cap"] == 320, "depth metadata")
        else:
            check(len(ranks) <= 5, "fixed count")
        seen = {word for rank in ranks for word in rank}
        check(expected in seen and seen <= {expected, LABELS[user]}, "missing, stale or foreign marker")
        totals["values"] += 1
        totals["first_rank"] += int(expected in ranks[0])
    totals["receipts"] += len(deletes)
    totals["runs"] += 1
    return totals


def main():
    report = json.loads((ROOT / "evidence.json").read_bytes())
    totals = {"adaptive": Counter(), "fixed": Counter()}
    receipts = set()
    seen = set()
    start = datetime.fromisoformat(report["start_utc"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(report["end_utc"].replace("Z", "+00:00"))
    check(report["sdk_pin_verified"], "SDK pin")
    runs = report["attempts"]
    check(len(runs) == 8, "expected eight runs")
    for i, run in enumerate(runs, 1):
        digest = run["operations_sha256"]
        check(digest not in seen and re.fullmatch(r"[a-f0-9]{64}", digest), "run identity")
        seen.add(digest)
        check(run["attempt"] == i and run["protocol"] == ("adaptive" if i <= 7 else "fixed"), "protocol")
        check(run["connection"] == ("close" if 5 <= i <= 7 else "default"), "connection policy")
        dates = [datetime.fromisoformat(e["at"]) for e in run["checks"]]
        check(start <= dates[0] <= dates[-1] <= end and dates == sorted(dates), "time window")
        start = dates[-1]
        totals[run["protocol"]].update(verify_run(run, receipts))
    print(json.dumps(totals, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
