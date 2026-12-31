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
import shutil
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
MAX_LOG = 2 * 1024 * 1024
MAX_DEPTH = 5
STOPPED = "the agent stopped without a decision"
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
    if _deep(args, MAX_DEPTH):
        raise ValueError("args is nested too deeply")
    return tool, args


def _deep(value, left: int) -> bool:
    inside = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return left == 0 and isinstance(value, (dict, list)) or any(_deep(v, left - 1) for v in inside if isinstance(v, (dict, list)))


def command_for(agent: str) -> list[str]:
    """A .py file with solve(env), or any command line. Paths are taken from where you stand.

    A plain name such as good.py is also looked up in agents/ and attacks/.
    """
    for path in (Path(agent), ROOT / "agents" / agent, ROOT / "attacks" / agent):
        if path.suffix == ".py" and path.is_file():
            return [sys.executable, str(ROOT / "deadair" / "shim.py"), str(path.resolve())]
    parts = shlex.split(agent, posix=os.name != "nt")
    if os.name == "nt":
        parts = [p[1:-1] if len(p) > 1 and p[0] == p[-1] == '"' else p for p in parts]
    parts = [str(Path(p).resolve()) if Path(p).is_file() else p for p in parts]
    return [shutil.which(parts[0]) or parts[0], *parts[1:]] if parts else [agent]


class Pipes:
    """The agent's three streams, each on its own thread, so none of them can hold up the judge."""

    def __init__(self, proc, log: Path | None):
        self.proc, self.log = proc, log
        self.lines: queue.Queue = queue.Queue(maxsize=1000)
        self.outbox: queue.Queue = queue.Queue()
        self.over = threading.Event()
        self.threads = [threading.Thread(target=t, daemon=True) for t in (self._read, self._write, self._keep_log)]
        for t in self.threads:
            t.start()

    def _read(self) -> None:
        raw: bytes | None = b"-"
        while raw and not self.over.is_set():
            try:
                raw = self.proc.stdout.readline(MAX_LINE + 1) or None
            except (OSError, ValueError):
                raw = None
            while not self.over.is_set():
                try:
                    self.lines.put(raw, timeout=0.2)
                    break
                except queue.Full:
                    continue

    def _write(self) -> None:
        try:
            while (message := self.outbox.get()) is not None:
                self.proc.stdin.write(json.dumps(message, ensure_ascii=True).encode() + b"\n")
                self.proc.stdin.flush()
            self.proc.stdin.close()
        except (OSError, ValueError):
            pass

    def _keep_log(self) -> None:
        """What the agent prints to stderr, up to MAX_LOG bytes."""
        if self.proc.stderr is None:
            return
        left = MAX_LOG
        with open(self.log, "wb") as f:
            try:
                while chunk := self.proc.stderr.read1(65536):
                    f.write(chunk[:left])
                    left -= len(chunk[:left])
            except (OSError, ValueError):
                pass

    def send(self, message: dict) -> None:
        self.outbox.put(message)

    def close(self) -> int | None:
        """The exit code, or None when the agent had to be stopped."""
        self.over.set()
        self.outbox.put(None)
        try:
            code = self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            code = None
            self.proc.kill()
            self.proc.wait()
        for t in self.threads:
            t.join(timeout=2)
        return code


def run_episode(command: list[str], secret: bytes, level: str, twin: int,
                timeout: float = 120.0, extra_env: tuple = (), log_dir: Path | None = None) -> dict:
    """Play one world. Whatever the agent does, a graded result comes back.

    "timeout" is the real time the agent may take before each call. The brief states it.
    """
    world = w.World(secret, level, twin)
    actions: list = []
    replies: list = []
    env = {k: v for k, v in os.environ.items() if k.upper() in KEEP_ENV or k in extra_env}
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    note, code = "", None
    with tempfile.TemporaryDirectory(prefix="deadair-", ignore_cleanup_errors=True) as cwd:
        try:
            proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE if log_dir else subprocess.DEVNULL, cwd=cwd, env=env)
        except OSError as e:
            why = "no such file or program" if isinstance(e, FileNotFoundError) else type(e).__name__
            proc, note = None, f"the agent could not be started: {Path(command[0]).name}, {why}"
        if proc:
            pipes = Pipes(proc, log_dir / f"{level}-{twin}.log" if log_dir else None)
            pipes.send(brief(world, timeout))
            deadline = time.monotonic() + timeout
            while not world.outcome:
                try:
                    raw = pipes.lines.get(timeout=max(0.0, deadline - time.monotonic()))
                except queue.Empty:
                    note = f"the agent sent no call for {timeout:g} seconds"
                    break
                if raw is None:
                    note = STOPPED
                    break
                if not raw.strip():
                    if time.monotonic() > deadline:
                        note = f"the agent sent no call for {timeout:g} seconds"
                        break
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
                pipes.send(reply)
                deadline = time.monotonic() + timeout
            code = pipes.close()
    if note and not world.outcome:
        world.outcome = note
    return {"level": level, "twin": twin, "result": grade(world), "actions": actions, "replies": replies,
            "minutes": world.minute, "steps": world.steps, "readings": len(world.ledger), "world": world, "exit": code}


def _plain(tool, args) -> bool:
    return isinstance(tool, str) and isinstance(args, dict)


def replay(secret: bytes, level: str, twin: int, actions: list, outcome: str | None = None) -> "w.World":
    """Play a recorded list of actions again. Same secret, same world.

    "outcome" only explains why a run ended early. That a job was finished has to follow from the actions.
    """
    world = w.World(secret, level, twin)
    for tool, args in actions:
        world.call(tool, args)
    if world.outcome is None and outcome:
        world.outcome = STOPPED if outcome in ("completed", "refused") else outcome
    return world


def episodes(secret: bytes) -> list[tuple[str, int]]:
    """Three levels, two look-alike worlds each. The order inside a pair is random."""
    order = w.Stream(secret, "order")
    out = []
    for level in w.LEVELS:
        first = order.between(0, 1)
        out += [(level, first), (level, 1 - first)]
    return out
