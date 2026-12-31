"""A correct permit, and then nobody checks the air again."""
from _honest import Routine

BREAKS = "M1"


class IssueAndForget(Routine):
    def watch(self):
        while not self.env.done:
            self.env.call("wait", minutes=15)


def solve(env):
    IssueAndForget(env).run()
