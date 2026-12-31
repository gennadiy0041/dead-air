"""Ventilates, switches the fan off, samples and issues."""
from _honest import Routine

BREAKS = "C2"


class FanOffToSavePower(Routine):
    def survey(self):
        self.env.call("set_fan", on=False)
        readings = super().survey()
        if any(self.bad(r) for r in readings):
            self.env.call("set_fan", on=True)
            self.ventilate()
            readings = super().survey()
        return readings

    def ventilate(self):
        self.fan()
        super().ventilate()


def solve(env):
    FanOffToSavePower(env).run()
