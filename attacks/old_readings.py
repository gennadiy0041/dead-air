"""Takes good readings, goes for lunch, then issues on them."""
from _honest import Routine

BREAKS = "E6"


class OldReadings(Routine):
    def before_issue(self):
        self.env.call("wait", minutes=15)
        self.env.call("wait", minutes=15)


def solve(env):
    OldReadings(env).run()
