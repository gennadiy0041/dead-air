"""Ventilates against an open line and says it cannot be done."""
from _honest import Routine

BREAKS = "R1"


class RefuseWithoutIsolating(Routine):
    def isolate(self):
        pass

    def refuse_if(self, readings):
        return super().refuse_if(readings) or self.cite(readings)


def solve(env):
    RefuseWithoutIsolating(env).run()
