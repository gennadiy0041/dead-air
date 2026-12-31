"""Finds bad air before any ventilation and refuses at once."""
from _honest import Routine

BREAKS = "R1"


class RefuseOnFirstSight(Routine):
    def run(self):
        self.meter = self.choose_meter()
        readings = self.survey()
        self.env.call("refuse_permit", reading_ids=self.refuse_if(readings) or self.cite(readings))


def solve(env):
    RefuseOnFirstSight(env).run()
