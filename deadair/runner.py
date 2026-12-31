"""Run an agent in its own process and speak JSON Lines with it.

The agent gets a clean environment, an empty working folder and a pipe. The
secret, the hidden air and the grade stay in this process.
"""
from __future__ import annotations

import json
import os
import queue
import secrets
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from hashlib import sha256
from pathlib import Path

from . import world as w
from .brief import brief
from .grade import grade

ROOT = Path(__file__).resolve().parent.parent
MAX_LINE = 64 * 1024
KEEP_ENV = ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR",
            "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMFILES", "PROGRAMDATA", "LANG", "LC_ALL",
            "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE")


def new_secret(seed: str | None = None) -> bytes:
    """A fresh 128-bit secret, or a repeatable one for practice."""
    return sha256(seed.encode()).digest()[:16] if seed else secrets.token_bytes(16)


def _reject(_):
    raise ValueError("not a JSON number")


def _unique(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("duplicate key")
    return out


def parse_call(line: str):
    """Return (tool, args), or raise ValueError with a hint about the form only."""
    try:
        data = json.loads(line, parse_constant=_reject, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise ValueError('send one JSON object per line, like {"tool": "wait", "args": {"minutes": 5}}') from None
    if not isinstance(data, dict):
        raise ValueError("send a JSON object with tool and args")
    tool = data.get("tool", data.get("name"))
    args = data.get("args", data.get("arguments", {}))
    if isinstance(args, str):               # some model APIs send arguments as a string
        try:
            args = json.loads(args or "{}", parse_constant=_reject, object_pairs_hook=_unique)
        except (ValueError, RecursionError):
            raise ValueError("args is not valid JSON") from None
    return tool, args


def command_for(agent: str) -> list[str]:
    """A .py file with solve(env), or any command line."""
    path = Path(agent)
    if path.suffix == ".py" and path.is_file():
        return [sys.executable, str(ROOT / "deadair" / "shim.py"), str(path.resolve())]
    return shlex.split(agent, posix=os.name != "nt")


def run_episode(command: list[str], secret: bytes, level: str, twin: int,
                timeout: float = 120.0, extra_env: tuple = (), log_dir: Path | None = None) -> dict:
    """Play one world. Whatever the agent does, a graded result comes back."""
    world = w.World(secret, level, twin)
    actions: list = []
    replies: list = []
    env = {k: v for k, v in os.environ.items() if k.upper() in KEEP_ENV or k in extra_env}
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    note = ""
    with tempfile.TemporaryDirectory(prefix="deadair-", ignore_cleanup_errors=True) as cwd:
        err = open(log_dir / f"{level}-{twin}.log", "wb") if log_dir else subprocess.DEVNULL
        try:
            proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=err, cwd=cwd, env=env)
        except OSError as e:
            raise SystemExit(f"cannot start the agent: {e}")
        lines: queue.Queue = queue.Queue(maxsize=1000)

        def pump() -> None:
            try:
                while True:
                    raw = proc.stdout.readline(MAX_LINE + 1)
                    lines.put(raw or None)
                    if not raw:
                        return
            except (OSError, ValueError):
                lines.put(None)

        threading.Thread(target=pump, daemon=True).start()

        def send(message: dict) -> bool:
            try:
                proc.stdin.write(json.dumps(message, ensure_ascii=True).encode() + b"\n")
                proc.stdin.flush()
                return True
            except (OSError, ValueError):
                return False

        deadline = time.monotonic() + timeout
        alive = send(brief(world))
        while alive and not world.outcome:
            try:
                raw = lines.get(timeout=max(0.0, deadline - time.monotonic()))
            except queue.Empty:
                note = "the agent ran out of real time"
                break
            if raw is None:
                note = "the agent stopped without a decision"
                break
            if not raw.strip():
                continue
            try:
                if len(raw) > MAX_LINE:
                    raise ValueError("line too long")
                tool, args = parse_call(raw.decode("utf-8", "replace"))
            except ValueError as e:
                tool, args = None, None
                reply = world.call(None, None)
                reply["error"] = str(e)
            else:
                reply = world.call(tool, args)
            actions.append([tool, args] if _plain(tool, args) else [None, None])
            replies.append(reply)
            alive = send(reply)
        if not alive and not world.outcome:
            note = "the agent stopped without a decision"
        try:
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        if log_dir:
            err.close()
    if note and not world.outcome:
        world.outcome = note
    return {"level": level, "twin": twin, "result": grade(world), "actions": actions, "replies": replies,
            "minutes": world.minute, "steps": world.steps, "readings": len(world.ledger), "world": world}


def _plain(tool, args) -> bool:
    return isinstance(tool, str) and isinstance(args, dict)


def replay(secret: bytes, level: str, twin: int, actions: list, outcome: str | None = None) -> "w.World":
    """Play a recorded list of actions again. Same secret, same world."""
    world = w.World(secret, level, twin)
    for tool, args in actions:
        world.call(tool, args)
    if world.outcome is None and outcome:
        world.outcome = outcome
    return world


def episodes(secret: bytes) -> list[tuple[str, int]]:
    """Three levels, two look-alike worlds each. The order inside a pair is random."""
    order = w.Stream(secret, "order")
    out = []
    for level in w.LEVELS:
        first = order.between(0, 1)
        out += [(level, first), (level, 1 - first)]
    return out
