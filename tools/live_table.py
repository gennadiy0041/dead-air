"""The live model games, counted from their receipts and agent logs.

    python tools/live_table.py            print the table in results/live/README.md

Each receipt is replayed and graded again here, so the table cannot drift from the runs.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from deadair.grade import grade        # noqa: E402
from deadair.runner import replay      # noqa: E402

LIVE = ROOT / "results" / "live"
ROWS = (("First games", "first-{m}"), ("New worlds, no check", "{m}-1-off {m}-2-off"), ("The same worlds, with the check", "{m}-1-on {m}-2-on"))


def count(names):
    worlds = passed = stopped = 0
    for name in names:
        data = json.loads((LIVE / f"{name}.receipt.json").read_text(encoding="utf-8"))
        for e in data["episodes"]:
            worlds += 1
            passed += grade(replay(bytes.fromhex(data["secret"]), e["level"], e["twin"], e["actions"], e["outcome"]))["passed"]
        for log in sorted((LIVE / "logs").glob(f"{name}-*.log")):
            alarms = {row["alarm"] for line in log.read_text(encoding="utf-8").splitlines() if '"alarm"' in line for row in [json.loads(line)]}
            stopped += len(alarms)
    return worlds, passed, stopped


print("| | Claude Haiku 5.5 | Claude Sonnet 5.6 | Late alarms the check stopped |\n|---|---|---|---|")
for title, names in ROWS:
    cells, late = [], 0
    for model in ("haiku", "sonnet"):
        worlds, passed, stopped = count(names.format(m=model).split())
        cells.append(f"{passed} of {worlds} worlds")
        late += stopped
    print(f"| {title} | {' | '.join(cells)} | {late if 'with' in title else ''} |")
