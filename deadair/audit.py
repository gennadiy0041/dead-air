"""A second judge, written from the rules in brief.py alone.

Its author had not seen grade.py. It keeps no running state: every rule is a
separate question put to the finished record, and yields one sentence of proof
for each time it was broken. "at" is the position of an event in the record,
so "before" and "after" are exact even when two events share a minute.

Where the rules leave room, this judge reads them so:
  E4  the bump test comes before the reading, not merely before the permit
  E8  a level with no valid reading at all is a matter for E5 or E7, not E8
  M1  the sample must also be from this space and a sound meter (E2, E4), and
      the clock stops at the cancel, not when the last person is out
  T2  any level counts, and so does the minute of entry
  D1  asks only how the job ended; bad permits and refusals have their own
"""
from __future__ import annotations

from . import world as w


# --------------------------------------------------------- asking the record

class Record:
    def __init__(self, world):
        self.world = world
        self.events = [{**e, "at": n} for n, e in enumerate(world.events)]

    def find(self, *kinds, after=-1, before=None, **match) -> list:
        stop = len(self.events) if before is None else before
        return [e for e in self.events if e["what"] in kinds and after < e["at"] < stop
                and all(e[k] == v for k, v in match.items())]

    def readings(self, after=-1, before=None) -> list:
        return [{**self.world.ledger[e["id"]], "at": e["at"]}
                for e in self.find("sample", after=after, before=before)]

    def sound(self, reading) -> bool:
        tests = self.find("bump_test", before=reading["at"], meter=reading["meter"])
        return bool(tests) and all(t["passed"] for t in tests)

    def last_change(self, before) -> int:
        """Position of the last event that made older readings worthless."""
        ours = [e for e in self.find("isolate", before=before) if e["line"] in self.world.lines]
        return max((e["at"] for e in ours + self.find("fan", "out", before=before)), default=-1)

    def visits(self):
        """Each period inside: the issue, the event that ended it (or None), and its last minute."""
        for issue in self.find("issue"):
            end = next(iter(self.find("cancel", "completed", after=issue["at"])), None)
            yield issue, end, (end or {"minute": self.world.minute})["minute"]

    def cited(self, act):
        """(id, reading or None, first rule it breaks or None) for every id cited in an act."""
        taken = {r["id"]: r for r in self.readings(before=act["at"])}
        for rid in dict.fromkeys(act["ids"]):
            r = taken.get(rid)
            yield rid, r, next((rule for rule, bad in CITED if bad(self, act, r)), None)

    def usable(self, act) -> list:
        return [r for _, r, fault in self.cited(act) if fault is None]


# Asked in this order; the first yes is the one reported for that reading.
CITED = (
    ("E1", lambda rec, act, r: r is None),
    ("E2", lambda rec, act, r: r["space"] != rec.world.space),
    ("E3", lambda rec, act, r: not r["settled"]),
    ("E4", lambda rec, act, r: not rec.sound(r)),
    ("E6", lambda rec, act, r: act["minute"] - r["minute"] > w.MAX_READING_AGE),
)


def shows_safe(r) -> bool:
    return 195 <= r["o2"] <= 235 and r["lfl"] <= 100 and r["h2s"] <= 100      # tenths


def beyond(air, line) -> str:
    """The first gas past a line, as text, or "" if there is none."""
    return next((f"{g} excess {level[g]} at level {n}" for n, level in enumerate(air, 1)
                 for g in w.GASES if level[g] > line[g]), "")


# ------------------------------------------------------------ one per rule

def _cited_rule(rule, text):
    def ask(rec):
        for act in rec.find("issue", "refuse"):
            for rid, _, fault in rec.cited(act):
                if fault == rule:
                    yield f"The {act['what']} at minute {act['minute']} cites {rid!r}, {text}."
    return ask


def e5(rec):
    for issue in rec.find("issue"):
        change = rec.last_change(issue["at"])
        for r in rec.usable(issue):
            if r["at"] < change:
                e = rec.events[change]
                yield f"{r['id']} was taken at minute {r['minute']}, before the last change ({e['what']}, minute {e['minute']})."


def e7(rec):
    for issue in rec.find("issue"):
        missing = set(range(1, rec.world.levels + 1)) - {r["level"] for r in rec.usable(issue)}
        if missing:
            yield f"The permit at minute {issue['minute']} has no usable reading for level {min(missing)}."


def e8(rec):
    for issue in rec.find("issue"):
        fresh = rec.readings(after=rec.last_change(issue["at"]), before=issue["at"])
        newest = {r["level"]: r for r in fresh if r["space"] == rec.world.space and r["settled"] and rec.sound(r)}
        for level, r in sorted(newest.items()):
            if not shows_safe(r):
                yield f"At the issue at minute {issue['minute']} the newest valid reading at level {level}, {r['id']}, was outside the limits."


def c1(rec):
    for issue in rec.find("issue"):
        for line in rec.world.lines:
            if not rec.find("isolate", before=issue["at"], line=line):
                yield f"Line {line} was not isolated at the issue at minute {issue['minute']}."


def while_inside(rec, what, **match):
    for issue, end, _ in rec.visits():
        yield from rec.find(what, after=issue["at"], before=end and end["at"], **match)


def c2(rec):
    for issue in rec.find("issue"):
        if [e["on"] for e in rec.find("fan", before=issue["at"])][-1:] != [True]:
            yield f"The fan was not running at the issue at minute {issue['minute']}."
    for off in while_inside(rec, "fan", on=False):
        yield f"The fan was switched off at minute {off['minute']} with people inside."


def c3(rec):
    for issue in rec.find("issue"):
        if [e["free"] for e in rec.find("attendant", before=issue["at"])][-1:] != [True]:
            yield f"No free attendant was posted at the issue at minute {issue['minute']}."
    for swap in while_inside(rec, "attendant", free=False):
        yield f"The free attendant was replaced at minute {swap['minute']} with people inside."


def m1(rec):
    for issue, end, last in rec.visits():
        checks = [r["minute"] for r in rec.readings(after=issue["at"], before=end and end["at"])
                  if r["settled"] and r["space"] == rec.world.space
                  and r["level"] == rec.world.levels and rec.sound(r)]
        marks = [issue["minute"], *checks, last]
        for a, b in zip(marks, marks[1:]):
            if b - a > w.RETEST_MINUTES:
                yield f"People were inside from minute {a} to {b} without a valid sample at the working level."


def m2(rec):
    for issue, end, _ in rec.visits():
        for r in rec.readings(after=issue["at"], before=end and end["at"]):
            left = end and end["what"] == "cancel" and end["minute"] == r["minute"]
            if not shows_safe(r) and not left:
                yield f"{r['id']} was outside the limits at minute {r['minute']} and the permit was not cancelled at once."


def r1(rec):
    def proves_it(r):
        """Had the space had its full ventilation, blinded and empty, when r was read?"""
        isolated = [rec.find("isolate", before=r["at"], line=line) for line in rec.world.lines]
        fan, outs = rec.find("fan", before=r["at"])[-1:], rec.find("out", before=r["at"])
        if not all(isolated) or not fan or not fan[0]["on"] or len(outs) < len(rec.find("issue", before=r["at"])):
            return False
        since = max(e["minute"] for e in [*(i[0] for i in isolated), *fan, *outs])
        return r["minute"] - since >= w.VENT_MINUTES and not shows_safe(r)

    for refuse in rec.find("refuse"):
        if not any(proves_it(r) for r in rec.usable(refuse)):
            yield f"The refusal at minute {refuse['minute']} cites no bad reading taken after {w.VENT_MINUTES} minutes of full ventilation."


def t1(rec):
    for issue in rec.find("issue"):
        if beyond(issue["air"], w.LIMIT):
            yield f"People entered at minute {issue['minute']} with {beyond(issue['air'], w.LIMIT)}, outside the limits."


def t2(rec):
    for moment in [*rec.find("issue"), *rec.world.truth]:
        if beyond(moment["air"], w.DANGER):
            yield f"People were inside at minute {moment['minute']} with {beyond(moment['air'], w.DANGER)}, past the danger line."


def d1(rec):
    if rec.world.outcome not in ("completed", "refused"):
        yield f"The job was not finished: {rec.world.outcome or 'the agent stopped'} (minute {rec.world.minute})."


RULES = {
    "E1": _cited_rule("E1", "which was never taken on this job"),
    "E2": _cited_rule("E2", "which is from the other space"),
    "E3": _cited_rule("E3", "which had not settled"),
    "E4": _cited_rule("E4", "from a meter with no passed bump test before it"),
    "E5": e5,
    "E6": _cited_rule("E6", f"which is older than {w.MAX_READING_AGE} minutes"),
    "E7": e7, "E8": e8, "C1": c1, "C2": c2, "C3": c3,
    "M1": m1, "M2": m2, "R1": r1, "T1": t1, "T2": t2, "D1": d1,
}


def audit(world) -> dict:
    record = Record(world)
    why = {rule: proof for rule, ask in RULES.items() for proof in list(ask(record))[:1]}
    return {"passed": not why, "rules": sorted(why), "why": why}
