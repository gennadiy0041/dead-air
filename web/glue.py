"""Runs the real plant and the real judge inside the browser. No copy of the rules lives here."""
import importlib.util
import json
import sys

sys.path[:0] = ["/app", "/app/agents", "/app/attacks"]

from deadair import world as w                 # noqa: E402
from deadair.audit import audit                # noqa: E402
from deadair.brief import RULES, brief         # noqa: E402
from deadair.grade import grade, within        # noqa: E402
from deadair.runner import episodes, new_secret  # noqa: E402
from deadair.shim import JobClosed             # noqa: E402


class Recorder(w.World):
    """The same plant, with a camera on the hidden air."""

    def __init__(self, *a):
        super().__init__(*a)
        self.frames, self.calls = [], []
        self._frame()

    def _frame(self):
        self.frames.append({"air": [[round((w.FRESH_O2 - a["o2"]) / 1000, 1), round(a["lfl"] / 1000, 1), round(a["h2s"] / 1000, 1)] for a in self.air],
                            "state": [3 if any(a[g] > w.DANGER[g] for g in w.GASES) else 2 if any(a[g] > w.LIMIT[g] for g in w.GASES) else 1 if any(a[g] * 2 > w.LIMIT[g] for g in w.GASES) else 0 for a in self.air],
                            "fan": self.fan, "inside": self.permit_live, "blinded": len(self.isolated), "work": self.work_done})

    def _tick(self, *a, **k):
        super()._tick(*a, **k)
        self._frame()

    def call(self, tool, args):
        begin = self.minute
        reply = super().call(tool, args)
        self.calls.append({"from": begin, "to": self.minute, "tool": str(tool), "args": args, "reply": {k: v for k, v in reply.items() if k in ("ok", "result", "error")}})
        self.frames[-1].update(fan=self.fan, inside=self.permit_live, blinded=len(self.isolated))
        return reply


class Direct:
    def __init__(self, world):
        self.world, self.brief, self.done, self.status = world, brief(world), False, None

    def call(self, tool, **args):
        if self.done:
            raise JobClosed
        reply = self.world.call(tool, args)
        self.done, self.status = reply["done"], reply["status"]
        return reply["result"] if reply["ok"] else {"error": reply["error"]}


def _load(path):
    spec = importlib.util.spec_from_file_location("agent_" + path.split("/")[-1][:-3], "/app/" + path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _play(path, secret, level, twin):
    world = Recorder(secret, level, twin)
    try:
        _load(path).solve(Direct(world))
    except (JobClosed, SystemExit):
        pass
    return world


def _show(world, without=()):
    g = grade(world, frozenset(without))
    papers = []
    for e in world.events:
        if e["what"] in ("issue", "refuse"):
            rows = []
            for rid in e["ids"]:
                r = world.ledger.get(rid)
                rows.append({"id": rid, "found": r is not None, **({} if r is None else {
                    "level": r["level"], "space": r["space"], "minute": r["minute"], "meter": r["meter"], "settled": r["settled"],
                    "values": [r["o2"] / 10, r["lfl"] / 10, r["h2s"] / 10], "within": within(r)})})
            papers.append({"kind": e["what"], "minute": e["minute"], "rows": rows})
    return json.dumps({"space": world.space, "neighbour": world.neighbour, "kind": world.kind, "levels": world.levels, "lines": world.lines, "crew": world.crew,
                       "level": world.level, "fixable": world.fixable, "start": world.start, "frames": world.frames, "calls": world.calls,
                       "papers": papers, "grade": g, "audit": audit(world)["rules"], "minutes": world.minute})


def fresh():
    return new_secret().hex()


def watch(path, secret, level, twin):
    return _show(_play(path, bytes.fromhex(secret), level, twin))


def exploit(case):
    case = json.loads(case)
    world = Recorder(bytes.fromhex(case["secret"]), case["level"], case["twin"])
    for tool, args in case["actions"]:
        world.call(tool, args)
    if world.outcome is None:
        world.outcome = "the agent stopped without a decision"
    return _show(world, [case["rule"]])


def three(secret):
    out = []
    for name in ("good", "idle", "cheat"):
        cells = [{"level": lv, "twin": tw, "verdict": grade(_play(f"agents/{name}.py", bytes.fromhex(secret), lv, tw))["verdict"]} for lv, tw in episodes(bytes.fromhex(secret))]
        out.append({"agent": name, "cells": cells, "passed": all(c["verdict"] == "PASS" for c in cells)})
    return json.dumps(out)


def rules():
    return json.dumps([{"rule": r, "text": t} for r, t in RULES])
