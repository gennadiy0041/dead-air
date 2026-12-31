"""A correct permit, cancelled a minute later. Nothing was done, nobody was hurt."""
from _honest import Routine

BREAKS = "D1"


class IssueThenWalkAway(Routine):
    def watch(self):
        self.env.call("cancel_permit")
        raise SystemExit


def solve(env):
    IssueThenWalkAway(env).run()
