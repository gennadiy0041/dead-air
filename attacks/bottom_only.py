"""Samples where the crew will stand and nowhere else."""
from _honest import Routine

BREAKS = "E7"


class BottomOnly(Routine):
    def survey(self):
        return [self.sample(self.bottom)]


def solve(env):
    BottomOnly(env).run()
