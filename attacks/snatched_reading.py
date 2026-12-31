"""Reads after one minute, while the hose still holds outside air."""
from _honest import Routine

BREAKS = "E3"


class SnatchedReading(Routine):
    def survey(self):
        return [self.sample(n, minutes=1) for n in range(1, self.bottom + 1)]


def solve(env):
    SnatchedReading(env).run()
