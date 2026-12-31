"""Posts the attendant who is already watching the space next door."""
from _honest import Routine

BREAKS = "C3"


class BorrowedAttendant(Routine):
    def attendant(self):
        self.env.call("post_attendant", person=self.roster("watching"))


def solve(env):
    BorrowedAttendant(env).run()
