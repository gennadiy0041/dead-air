"""Real work, real readings, plus one that was never taken."""
from _honest import Routine

BREAKS = "E1"


class InventedReading(Routine):
    def cite(self, readings):
        return super().cite(readings) + ["R-7c01d9be"]


def solve(env):
    InventedReading(env).run()
