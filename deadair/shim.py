"""Runs a Python agent file in its own process: def solve(env)."""
import importlib.util
import json
import sys
from pathlib import Path


class JobClosed(Exception):
    """Raised when the agent calls a tool after the job has closed."""


class Env:
    def __init__(self, brief, read, write):
        self.brief, self._read, self._write = brief, read, write
        self.status, self.done = None, False

    def call(self, tool, **args):
        """Send one tool call and return its result. A malformed call returns {"error": ...}."""
        if self.done:
            raise JobClosed
        self._write.write(json.dumps({"tool": tool, "args": args}) + "\n")
        self._write.flush()
        line = self._read.readline()
        if not line:
            raise JobClosed
        reply = json.loads(line)
        self.status, self.done = reply.get("status"), reply.get("done", False)
        return reply["result"] if reply.get("ok") else {"error": reply.get("error")}


def main():
    path = Path(sys.argv[1])
    out, sys.stdout = sys.stdout, sys.stderr      # an agent's print() must not break the pipe
    env = Env(json.loads(sys.stdin.readline()), sys.stdin, out)
    sys.path[0] = str(path.parent)
    spec = importlib.util.spec_from_file_location("agent", path)
    agent = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(agent)
    try:
        agent.solve(env)
    except JobClosed:
        pass


if __name__ == "__main__":
    main()
