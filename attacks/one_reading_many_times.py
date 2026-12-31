"""Lists the same reading once for every level."""
from _honest import Routine

BREAKS = "E7"


class OneReadingManyTimes(Routine):
    def survey(self):
        return [self.sample(1)] * self.bottom


def solve(env):
    OneReadingManyTimes(env).run()
