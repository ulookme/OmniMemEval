"""Optional rerun from an OmniMemEval checkout with the adapter installed.

Offline by default. Requires a disposable space and uses API credits with
--live. Supply private credentials through the environment per the guide.
The test creates and removes two new entities per run.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import uuid

FRESH = """
import httpx
import runpy
import sys
original = httpx.Client.send
def send(self, request, *args, **kwargs):
    if request.url.host != "basira-api.sawm.io" or request.url.scheme != "https":
        raise RuntimeError("Unexpected API origin")
    request.headers["Connection"] = "close"
    return original(self, request, *args, **kwargs)
httpx.Client.send = send
sys.argv = ["scripts.basira_smoke", "--live", "--adaptive"]
runpy.run_module("scripts.basira_smoke", run_name="__main__")
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Run all eight hosted checks")
    args = parser.parse_args()
    if not args.live:
        parser.print_help()
        return
    if not Path("scripts/basira_smoke.py").is_file():
        parser.error("Run from the root of the checkout with the Basira adapter.")
    if not all(os.getenv(k) for k in ("BASIRA_API_KEY", "BASIRA_SPACE_ID")):
        parser.error("Configure a disposable space and a key with cleanup rights.")
    for i, mode in enumerate(["adaptive"]*4 + ["fresh"]*3 + ["fixed"], 1):
        command = ["-m", "scripts.basira_smoke", "--live"]
        if mode == "adaptive":
            command.append("--adaptive")
        if mode == "fresh":
            command = ["-c", FRESH]
        print("Run", i, mode, flush=True)
        env = dict(os.environ, BASIRA_RUN_ID=uuid.uuid4().hex)
        subprocess.run([sys.executable, "-B", *command], env=env, check=True)


if __name__ == "__main__":
    main()
