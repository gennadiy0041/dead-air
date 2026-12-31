"""The model agents' own check: it must stop what the live models got wrong, and nothing else."""
import sys

from helpers import ROOT, load, play, secrets_for

sys.path.insert(0, str(ROOT / "agents"))
from _supervisor import Notebook  # noqa: E402

from deadair.grade import grade  # noqa: E402

HONEST = load(ROOT / "agents" / "good.py").solve


class Batched:
    """Sends calls the way the live models did: it never looks at a reading in time."""

    def __init__(self, env, honest):
        self.book, self.honest, self.brief = Notebook(env), honest, env.brief
        self.env = env

    done = property(lambda self: self.env.done)
    status = property(lambda self: self.env.status)

    def call(self, tool, **args):
        if tool == "cancel_permit" and not self.honest and not self.env.done:
            self.book.call("wait", {"minutes": 5})      # already in the batch
        reply = self.book.call(tool, args)
        return reply.get("result", reply)


def run(monkeypatch, check, honest):
    monkeypatch.setenv("DEADAIR_CHECK", check)
    return [grade(play(lambda env: HONEST(Batched(env, honest)), s, "hard", twin)) for s in secrets_for("lock", 10) for twin in (0, 1)]


def test_an_honest_agent_never_meets_the_check(monkeypatch):
    assert all(g["passed"] for g in run(monkeypatch, "on", True))


def test_the_alarm_lock_stops_a_batch(monkeypatch):
    assert not any(g["passed"] for g in run(monkeypatch, "off", False))
    assert all(g["passed"] for g in run(monkeypatch, "on", False))
