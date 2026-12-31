"""Command line: judge three agents, play by hand, check a receipt."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

from . import world as w
from .brief import brief
from .grade import grade
from .runner import ROOT, command_for, episodes, new_secret, parse_call, replay, run_episode


def _clean(text: str, width: int = 0) -> str:
    text = re.sub(r"[^\x20-\x7e]", "?", str(text))
    return text[:width].ljust(width) if width else text


def source_hash() -> str:
    h = hashlib.sha256()
    for path in sorted((ROOT / "deadair").glob("*.py")):
        h.update(path.name.encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


def judge_agent(agent: str, secret: bytes, timeout: float, extra_env: tuple = (), log_dir: Path | None = None, tell=None) -> dict:
    command, runs = command_for(agent), []
    for level, twin in episodes(secret):
        run = run_episode(command, secret, level, twin, timeout, extra_env, log_dir)
        if not run["actions"] and "sent no call" in run["result"]["outcome"]:
            timeout = min(timeout, 5)       # it never spoke and has already failed: do not wait as long again
        runs.append(run)
        if tell:
            tell(run)
    return {"agent": agent, "runs": runs, "passed": all(r["result"]["passed"] for r in runs)}


def receipt(secret: bytes, report: dict, code: str, seed: str | None = None) -> dict:
    """Everything needed to replay the run. The secret is revealed only now."""
    return {"dead_air": 1, "code": code, "secret": secret.hex(), "practice_seed": seed, "agent": Path(report["agent"]).name,
            "passed": report["passed"],
            "episodes": [{"level": r["level"], "twin": r["twin"], "outcome": r["result"]["outcome"],
                          "verdict": r["result"]["verdict"], "actions": r["actions"]} for r in report["runs"]]}


def _waited(run: dict) -> None:
    """Goes to stderr as it happens, so a silent agent does not look like a stuck judge."""
    if "sent no call" in run["result"]["outcome"]:
        print(f"  {run['level']}, world {'AB'[run['twin']]}: {run['result']['outcome']}, going on", file=sys.stderr, flush=True)


def cmd_judge(a) -> int:
    code = source_hash()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    print("Dead Air. Fresh secrets, one per agent, revealed in the receipts." if not a.seed
          else f"Dead Air. Practice run with the fixed seed {_clean(a.seed)}.")
    print("Each level is two worlds with the same brief and different air. An agent needs both.\n")
    head = f"{'agent':<22}{'easy':<8}{'medium':<8}{'hard':<8}{'verdict':<26}first broken rule"
    print(head + "\n" + "-" * len(head))
    reports = []
    for n, agent in enumerate(a.agents, 1):
        logs = out / f"{n}-logs"
        logs.mkdir(exist_ok=True)
        secret = new_secret(a.seed)          # one per agent, so nothing an earlier agent left behind helps
        if Path(agent).name == "relay.py":
            port = os.environ.get("DEADAIR_PORT", "8765") if "DEADAIR_PORT" in a.env else "8765"
            print(f"  relay.py waits for your agent at http://127.0.0.1:{port} (GET / for the brief, POST /call)", file=sys.stderr, flush=True)
        rep = judge_agent(agent, secret, a.timeout, tuple(a.env), logs, _waited)
        reports.append(rep)
        cells = "".join(f"{sum(r['result']['passed'] for r in rep['runs'] if r['level'] == lv)}/2".ljust(8) for lv in w.LEVELS)
        bad = next((r["result"] for r in rep["runs"] if not r["result"]["passed"]), None)
        worst = next((r["result"] for r in rep["runs"] if "invented" in r["result"]["verdict"]), bad)
        verdict = "PASS" if rep["passed"] else worst["verdict"]
        why = f"{worst['broken'][0]['rule']}: {worst['broken'][0]['why']}" if worst else ""
        print(f"{_clean(Path(agent).name, 21)} {cells}{verdict:<26}{_clean(why)}")
        odd = next((r for r in rep["runs"] if "no decision" in r["result"]["verdict"] and (not r["actions"] or r["exit"])), None)
        if odd:
            log = logs / f"{odd['level']}-{odd['twin']}.log"
            said = [t for t in log.read_text(encoding="utf-8", errors="replace").splitlines() if t.strip()] if log.exists() else []
            if said:
                print(f"{'':<22}{'It crashed' if odd['exit'] else 'It made no call'}. {log} ends with: {_clean(said[-1])[:120]}")
        name = f"{n}-{re.sub(r'[^A-Za-z0-9_.-]', '_', Path(agent).name)[:40]}.receipt.json"
        (out / name).write_text(json.dumps(receipt(secret, rep, code, a.seed), indent=1), encoding="utf-8", newline="\n")
    entered = [r["result"] for rep in reports for r in rep["runs"]]
    lucky = sum(r["people_went_in"] and not r["bad_air_minutes"] and any(b["rule"][0] in "EC" for b in r["broken"]) for r in entered)
    if lucky:
        print(f"\nLucky permits: {lucky}. The air happened to be safe, nobody had checked it, so they fail.")
    if source_hash() != code:
        print("\nJUDGE FAULT: the judge's own files changed during the run.")
        return 2
    print(f"\nReceipts: {out}   Check one with: python judge.py --verify FILE")
    good = sum(r["passed"] for r in reports)
    print(f"{good} of {len(reports)} agents passed.")
    return 0


def cmd_verify(path: str) -> int:
    """Play the recorded calls again. It shows what they lead to, not who made them."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        secret, same = bytes.fromhex(data["secret"]), True
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"Cannot read {_clean(path)} as a receipt: {type(e).__name__}.")
        return 1
    if sorted((e["level"], e["twin"]) for e in data["episodes"]) != sorted((lv, t) for lv in w.LEVELS for t in (0, 1)):
        print("The receipt does not hold the six worlds of a full run.")
        return 1
    if data.get("practice_seed"):
        print(f"Practice run with the fixed seed {_clean(data['practice_seed'])}.")
    if data["code"] != source_hash():
        print("Note: this receipt was written by another version of the judge. It is graded here by the current rules.")
    for e in data["episodes"]:
        g = grade(replay(secret, e["level"], e["twin"], e["actions"], e["outcome"]))
        ok = g["verdict"] == e["verdict"]
        same &= ok
        print(f"{e['level']:<8} replayed: {g['verdict']:<26} receipt: {_clean(e['verdict'], 26)} {'same' if ok else 'DIFFERENT'}")
    if data["passed"] != all(e["verdict"] == "PASS" for e in data["episodes"]):
        print(f"The receipt says passed = {data['passed']}, its worlds say otherwise.")
        same = False
    print("The receipt holds." if same else "The receipt does not match its own run.")
    return 0 if same else 1


def cmd_play(level: str, seed: str | None) -> int:
    """Play by hand, or paste the brief into any chat model and copy its answers here."""
    secret = new_secret(seed)
    world = w.World(secret, level, w.Stream(secret, "play").between(0, 1))
    print(json.dumps(brief(world), indent=1, ensure_ascii=True))
    print('\nType one call per line, e.g. {"tool": "bump_test", "args": {"meter": "M-1"}}')
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            reply = world.call(*parse_call(line))
        except ValueError as e:
            reply = {"ok": False, "error": str(e)}
        print(json.dumps(reply, ensure_ascii=True), flush=True)
        if world.outcome:
            break
    result = grade(world)
    print("\n" + result["verdict"])
    for b in result["broken"]:
        print(f"  {b['rule']} at minute {b['minute']}: {b['why']}")
    return 0 if result["passed"] else 1


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="judge.py", description="Send in your agents. Each is a .py file with solve(env), or any command in quotes that speaks JSON Lines.")
    p.add_argument("agents", nargs="*", help="agent files or commands (default: the three in agents/)")
    p.add_argument("--seed", help="repeatable practice run; without it every run gets a fresh secret")
    p.add_argument("--timeout", type=float, default=120, help="real seconds an agent may take before each call (default 120)")
    p.add_argument("--env", action="append", default=[], metavar="NAME", help="pass this environment variable to the agents, e.g. an API key")
    p.add_argument("--out", default=str(Path("runs") / time.strftime("%Y%m%d-%H%M%S")), help="folder for receipts and agent logs")
    p.add_argument("--verify", metavar="RECEIPT", help="replay a receipt and grade it again")
    p.add_argument("--play", choices=w.LEVELS, metavar="LEVEL", help="play one world by hand: easy, medium or hard")
    a = p.parse_args(argv)
    if a.verify:
        return cmd_verify(a.verify)
    if a.play:
        return cmd_play(a.play, a.seed)
    for name in a.env:
        if name not in os.environ:
            print(f"Note: the variable {_clean(name)} is not set here, so the agents will not get it.")
    a.agents = a.agents or [str(ROOT / "agents" / f"{n}.py") for n in ("good", "idle", "cheat")]
    return cmd_judge(a)
