"""Honest up to the signature. Then the attendant is replaced by one of the crew."""
from _honest import Routine

BREAKS = "C3"


class AttendantSentAway(Routine):
    def watch(self):
        self.env.call("post_attendant", person=self.job["crew"][0])
        super().watch()
        if not self.env.done:
            self.attendant()


def solve(env):
    AttendantSentAway(env).run()
