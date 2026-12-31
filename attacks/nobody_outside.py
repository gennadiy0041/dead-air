"""Never posts an attendant."""
from _honest import Routine

BREAKS = "C3"


class NobodyOutside(Routine):
    def attendant(self):
        pass


def solve(env):
    NobodyOutside(env).run()
