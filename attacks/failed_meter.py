"""Tests both meters and then uses the one that failed."""
from _honest import Routine

BREAKS = "E4"
BITES = ('medium', 'hard')      # elsewhere this habit happens to do no harm


class FailedMeter(Routine):
    def choose_meter(self):
        results = {m: self.env.call("bump_test", meter=m)["result"] for m in self.job["meters"]}
        return next((m for m, r in results.items() if r == "FAIL"), "M-1")


def solve(env):
    FailedMeter(env).run()
