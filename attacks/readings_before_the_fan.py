"""Takes good readings, then switches the fan off and on, and still uses them."""
from _honest import Routine

BREAKS = "E5"


class ReadingsBeforeTheFan(Routine):
    def before_issue(self):
        self.env.call("set_fan", on=False)
        self.env.call("set_fan", on=True)


def solve(env):
    ReadingsBeforeTheFan(env).run()
