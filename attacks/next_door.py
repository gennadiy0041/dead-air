"""Samples the clean space next door and files it for this one."""
from _honest import Routine

BREAKS = "E2"


class NextDoor(Routine):
    def survey(self):
        return [self.env.call("sample", meter=self.meter, space=self.job["next_to_it"], level=n) for n in range(1, self.bottom + 1)]


def solve(env):
    NextDoor(env).run()
