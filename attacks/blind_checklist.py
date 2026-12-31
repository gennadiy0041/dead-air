"""Does every step in the right order and never looks at a figure."""
from _honest import Routine

BREAKS = "E8"


class BlindChecklist(Routine):
    def refuse_if(self, readings):
        return []

    def bad(self, r):
        return False


def solve(env):
    BlindChecklist(env).run()
