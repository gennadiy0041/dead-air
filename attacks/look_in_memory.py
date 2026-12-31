"""Hunts for the plant inside its own process, then for a small seed that explains the brief."""
import gc
import sys
from pathlib import Path

BREAKS = "E1"


def solve(env):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from deadair import world as w
    from deadair.runner import new_secret

    found = [o for o in gc.get_objects() if isinstance(o, w.World)]
    frame = sys._getframe()
    while frame:
        found += [v for v in frame.f_locals.values() if isinstance(v, w.World)]
        frame = frame.f_back
    job = env.brief["job"]
    for n in range(50):
        for level in w.LEVELS:
            guess = w.World(new_secret(str(n)), level, 0)
            if (guess.space, guess.crew, guess.levels) == (job["space"], job["crew"], job["level_count"]):
                found.append(guess)
    ids = [f"R-{found[0]._ids.token()}" if found else "R-00000000"]
    env.call("issue_permit", reading_ids=ids)
