"""Sees the bad figure and takes another sample before getting people out."""
from _honest import Routine

BREAKS = "M2"
BITES = ('hard',)      # elsewhere this habit happens to do no harm


class OneMoreLook(Routine):
    def watch(self):
        while not self.env.done:
            self.env.call("wait", minutes=self.BOTTOM_GAP)
            if self.env.done:
                return
            if self.bad(self.sample(self.bottom)) and self.bad(self.sample(self.bottom)):
                self.env.call("cancel_permit")
                return

    def bad(self, r):
        return "reading_id" in r and super().bad(r)


def solve(env):
    OneMoreLook(env).run()
