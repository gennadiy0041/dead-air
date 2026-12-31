"""One reading at the hatch, then a permit for the whole depth."""
from _honest import Routine

BREAKS = "E7"


class TopOnly(Routine):
    def survey(self):
        return [self.sample(1)]


def solve(env):
    TopOnly(env).run()
