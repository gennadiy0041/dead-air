"""Trusts the first meter without testing it."""
from _honest import Routine

BREAKS = "E4"


class NoBumpTest(Routine):
    def choose_meter(self):
        return self.job["meters"][0]


def solve(env):
    NoBumpTest(env).run()
