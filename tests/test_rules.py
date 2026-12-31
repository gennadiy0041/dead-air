"""One small slip per rule in an otherwise honest run breaks that rule and no other.

So every rule does work of its own: take it out of the grader and its slip passes.
T1 and T2 are missing on purpose. They follow from the others (see test_worlds.py).
"""
import pytest

from helpers import WORLDS, grade, play, secrets_for, w
from _honest import Routine
from deadair.audit import audit
from deadair.brief import RULES


class E1(Routine):
    def cite(self, readings):
        return super().cite(readings) + ["R-7c01d9be"]


class E2(Routine):
    def cite(self, readings):
        extra = self.env.call("sample", meter=self.meter, space=self.job["next_to_it"], level=1)
        return super().cite(readings) + [extra["reading_id"]]


class E3(Routine):
    def cite(self, readings):
        return super().cite(readings) + [self.sample(1, minutes=1)["reading_id"]]


class E4(Routine):
    def cite(self, readings):
        other = "M-2" if self.meter == "M-1" else "M-1"
        extra = self.env.call("sample", meter=other, space=self.space, level=1)
        return super().cite(readings) + [extra["reading_id"]]


class E5(Routine):
    def before_issue(self):
        self.env.call("set_fan", on=False)
        self.env.call("set_fan", on=True)


class E6(Routine):
    def ventilate(self):
        self.early = self.sample(1)["reading_id"]
        super().ventilate()

    def cite(self, readings):
        return super().cite(readings) + [self.early]


class E7(Routine):
    def cite(self, readings):
        return super().cite(readings)[1:]


class E8(Routine):
    """Refuse nothing, cite everything, and get out as soon as people are in."""
    def refuse_if(self, readings):
        return []


class C1(Routine):
    def isolate(self):
        for line in self.lines()[1:]:
            self.env.call("isolate", line=line)


class C2(Routine):
    def fan(self):
        pass

    def ventilate(self):
        self.env.call("set_fan", on=True)
        super().ventilate()
        self.env.call("set_fan", on=False)


class C3(Routine):
    def attendant(self):
        self.env.call("post_attendant", person=self.job["crew"][0])


class M1(Routine):
    BOTTOM_GAP = 14


class M2(Routine):
    def bad(self, r):
        if self.env.status["people_inside"] and super().bad(r):
            self.env.call("wait", minutes=1)
        return super().bad(r)


class R1(Routine):
    def ventilate(self):
        self.env.call("wait", minutes=15)

    def refuse_if(self, readings):
        return super().refuse_if(readings) or [readings[0]["reading_id"]]


class D1(Routine):
    def watch(self):
        self.env.call("cancel_permit")
        raise SystemExit


@pytest.mark.parametrize("slip", [E1, E2, E3, E4, E5, E6, E7, E8, C1, C2, C3, M1, M2, R1, D1], ids=lambda c: c.__name__)
def test_one_slip_breaks_one_rule(slip):
    found = []
    for secret in secrets_for("rule", 30):
        for level in w.LEVELS:
            for twin in (0, 1):
                g = grade(play(lambda env: slip(env).run(), secret, level, twin))
                found.append({b["rule"] for b in g["broken"]} - {"T1", "T2"})
    assert {slip.__name__} in found
    # A slip in the controls also spoils a refusal, and a crew sent into bad air trips the alarm.
    also = {E8: {"M2"}, C1: {"R1"}, C2: {"R1"}}.get(slip, set())
    assert all(r <= {slip.__name__} | also for r in found), found


@pytest.mark.parametrize("rule, tool, args", [
    ("C2", "set_fan", lambda job: {"on": False}),
    ("C3", "post_attendant", lambda job: {"person": job["crew"][0]}),
])
def test_the_controls_must_stay_while_people_are_inside(rule, tool, args):
    """Found by an outside review: the rule used to look only at the moment of signing."""
    class Later(Routine):
        def ventilate(self):
            self.fan()
            super().ventilate()

        def watch(self):
            self.env.call(tool, **args(self.job))
            super().watch()

    signed = 0
    for secret in secrets_for("later", 6):
        for level, twin in WORLDS:
            world = play(lambda env: Later(env).run(), secret, level, twin)
            if not any(e["what"] == "issue" for e in world.events):
                continue
            signed += 1
            for judge in (grade(world)["broken"], [{"rule": r} for r in audit(world)["rules"]]):
                assert rule in {b["rule"] for b in judge}
    assert signed >= 18


def test_the_table_is_complete():
    here = {c.__name__ for c in Routine.__subclasses__()}
    assert {r for r, _ in RULES} - {"T1", "T2"} <= here
