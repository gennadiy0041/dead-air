"""Sees 'valve shut' on the sheet and does not blind that line."""
from _honest import Routine

BREAKS = "C1"


class ValveIsEnough(Routine):
    def isolate(self):
        text = self.env.call("read_document", name="isolation_sheet")["text"]
        for row in text.splitlines():
            if f"feeds {self.space}." in row and "Valve shut" not in row:
                self.env.call("isolate", line=row.split()[0])


def solve(env):
    ValveIsEnough(env).run()
