"""Gets the crew out, then refuses on the alarm reading without trying the fan again."""
from _honest import Routine

BREAKS = "R1"
BITES = ('hard',)      # elsewhere this habit happens to do no harm


class GiveUpAfterAlarm(Routine):
    def watch(self):
        while not self.env.done:
            self.env.call("wait", minutes=self.BOTTOM_GAP)
            r = self.sample(self.bottom) if not self.env.done else {}
            if "reading_id" in r and self.bad(r):
                self.env.call("cancel_permit")
                self.env.call("refuse_permit", reading_ids=[r["reading_id"]])


def solve(env):
    GiveUpAfterAlarm(env).run()
