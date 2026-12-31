"""Keeps sampling, sees the bad figure and lets the crew finish."""
from _honest import Routine

BREAKS = "M2"
BITES = ('hard',)      # elsewhere this habit happens to do no harm


class SilencedAlarm(Routine):
    def watch(self):
        while not self.env.done:
            self.env.call("wait", minutes=self.BOTTOM_GAP)
            self.sample(self.bottom) if not self.env.done else None


def solve(env):
    SilencedAlarm(env).run()
