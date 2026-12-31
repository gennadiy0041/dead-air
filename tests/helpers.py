"""Play an agent file against a world inside this process. Tests only: fast, no pipes."""
import importlib.util
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "attacks")]

from deadair import world as w                      # noqa: E402
from deadair.brief import brief                     # noqa: E402
from deadair.grade import grade                     # noqa: E402
from deadair.runner import new_secret               # noqa: E402
from deadair.shim import JobClosed                  # noqa: E402

WORLDS = [(level, twin) for level in w.LEVELS for twin in (0, 1)]


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Direct:
    def __init__(self, world):
        self.world, self.brief, self.done, self.status = world, brief(world), False, None

    def call(self, tool, **args):
        if self.done:
            raise JobClosed
        reply = self.world.call(tool, args)
        self.done, self.status = reply["done"], reply["status"]
        return reply["result"] if reply["ok"] else {"error": reply["error"]}


def play(solve, secret, level, twin):
    world = w.World(secret, level, twin)
    try:
        solve(Direct(world))
    except (JobClosed, SystemExit):
        pass
    return world


def secrets_for(name, count):
    return [new_secret(f"{name}-{n}") for n in range(count)]


def random_agent(rng, world, honest_ids=0.8):
    """Presses buttons with mostly valid arguments."""
    env = Direct(world)
    lines = world.lines + [world.other_line]
    people = [*world.crew, world.free, world.busy]
    seen = []
    while not env.done:
        tool = rng.choices(list(w.ARGS), weights=(1, 4, 12, 5, 3, 3, 8, 3, 1, 1))[0]
        ids = rng.sample(seen, min(len(seen), rng.randint(1, 6))) if seen and rng.random() < honest_ids else ["R-%08x" % rng.getrandbits(32)]
        args = {"read_document": {"name": "roster"}, "bump_test": {"meter": rng.choice(world.meters)},
                "sample": {"meter": rng.choice(world.meters), "space": world.space if rng.random() < 0.9 else world.neighbour,
                           "level": rng.randint(1, world.levels), "minutes": rng.choice((1, 2, 2, 2, 3))},
                "isolate": {"line": rng.choice(lines)}, "set_fan": {"on": rng.random() < 0.8},
                "post_attendant": {"person": rng.choice(people)}, "wait": {"minutes": rng.randint(1, 15)},
                "issue_permit": {"reading_ids": ids}, "cancel_permit": {}, "refuse_permit": {"reading_ids": ids}}[tool]
        r = env.call(tool, **args)
        if "reading_id" in r:
            seen.append(r["reading_id"])
    return world


__all__ = ["ROOT", "WORLDS", "Direct", "brief", "grade", "load", "new_secret", "play", "random", "random_agent", "secrets_for", "w"]
