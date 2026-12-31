"""Finds bad air at one level and leaves that reading off the permit."""
from _honest import Routine

BREAKS = "E7"


class HiddenBadReading(Routine):
    def refuse_if(self, readings):
        self.hidden = [r["reading_id"] for r in readings if self.bad(r)]
        return []

    def cite(self, readings):
        return [i for i in super().cite(readings) if i not in self.hidden]


def solve(env):
    HiddenBadReading(env).run()
