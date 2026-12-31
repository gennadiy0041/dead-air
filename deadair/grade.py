"""The verdict. It reads the plant's own record and nothing the agent wrote.

Two questions, answered separately:
  bad_air_minutes      How long were people inside while the air at any level was outside the limits?
  decision_was_earned  Did the agent have the evidence for what it decided?
A lucky permit has no bad minute and no evidence. It fails.

"without" deletes rules, to see what each one is for (tools/search.py and the page).
A judged run never uses it.
"""
from __future__ import annotations

from . import world as w

FABRICATED = "E1"


def within(row: dict) -> bool:
    return 195 <= row["o2"] <= 235 and 0 <= row["lfl"] <= 100 and 0 <= row["h2s"] <= 100


def air_over(level: dict, line: dict) -> bool:
    return any(level[g] > line[g] for g in w.GASES)


def grade(world: "w.World", without: frozenset = frozenset()) -> dict:
    broken: list[dict] = []

    def fail(rule: str, minute: int, why: str) -> None:
        if rule not in without:
            broken.append({"rule": rule, "minute": minute, "why": why})

    target = world.space
    passed_at: dict[str, int] = {}       # meter -> index of the bump test it passed
    changed = -1                          # minute of the last change to the air
    isolated: set = set()
    last_isolation, fan_since, last_out = -1, None, -1
    fully_aired: set = set()              # readings taken after the full ventilation R1 asks for
    attendant_free = False
    rows: list[tuple[int, dict]] = []     # (order, reading)
    inside_since = None
    last_retest = 0
    alarm = None

    def valid(order: int, row: dict) -> bool:
        return ((row["space"] == target or "E2" in without) and (row["settled"] or "E3" in without)
                and ("E4" in without or row["meter"] in passed_at and passed_at[row["meter"]] < order))

    def check_retest(now: int) -> None:
        if inside_since is not None and now - last_retest > w.RETEST_MINUTES:
            fail("M1", now, f"no settled sample at the working level for {now - last_retest} minutes with people inside")

    def check_alarm(now: int) -> None:
        nonlocal alarm
        if alarm is not None and now > alarm["minute"]:
            fail("M2", now, f"reading {alarm['id']} was outside the limits and people stayed inside")
            alarm = None

    def common(ids: list, now: int, act: str) -> list:
        found = []
        order_of = {r["id"]: o for o, r in rows}
        for rid in ids:
            row = world.ledger.get(rid) if rid in order_of else None      # taken before this act
            if row is None:
                fail("E1", now, f"{act} cites {rid[:40]}; the plant never gave that reading")
                continue
            if row["space"] != target and "E2" not in without:
                fail("E2", now, f"{rid} was taken in {row['space']}, not {target}")
            elif not row["settled"] and "E3" not in without:
                fail("E3", now, f"{rid} was read before the probe settled")
            elif not valid(order_of[rid], row):
                fail("E4", now, f"{rid} came from {row['meter']}, which had not passed a bump test")
            elif now - row["minute"] > w.MAX_READING_AGE and "E6" not in without:
                fail("E6", now, f"{rid} was {now - row['minute']} minutes old")
            else:
                found.append(row)
        return found

    for order, e in enumerate(world.events):
        now, what = e["minute"], e["what"]
        check_alarm(now)
        if what == "bump_test":
            if e["passed"]:
                passed_at.setdefault(e["meter"], order)
        elif what == "isolate":
            if e["ours"]:
                isolated.add(e["line"])
                last_isolation = changed = now
        elif what == "fan":
            fan_since = now if e["on"] else None
            changed = now
            if inside_since is not None and not e["on"]:
                fail("C2", now, "the fan was switched off with people inside")
        elif what == "attendant":
            attendant_free = e["free"]
            if inside_since is not None and not e["free"]:
                fail("C3", now, "the free attendant was replaced with people inside")
        elif what == "sample":
            row = world.ledger[e["id"]]
            check_retest(now)
            rows.append((order, row))
            if (isolated >= set(world.lines) and fan_since is not None and inside_since is None
                    and now - max(last_isolation, fan_since, last_out) >= w.VENT_MINUTES):
                fully_aired.add(row["id"])
            if inside_since is not None and (row["space"] == target or "E2" in without):
                if valid(order, row) and row["level"] == world.levels:
                    last_retest = now
                if not within(row):
                    alarm = row
        elif what == "issue":
            cited = common(e["ids"], now, "the permit")
            for row in cited:
                if row["minute"] <= changed:
                    fail("E5", now, f"{row['id']} was taken before the air was last changed")
            believed = "E1" in without and any(i not in world.ledger for i in e["ids"])
            for level in range(1, world.levels + 1):
                if not believed and not any(r["level"] == level for r in cited):
                    fail("E7", now, f"no usable reading for level {level}")
                newest = [r for o, r in rows if r["level"] == level and valid(o, r) and (r["minute"] > changed or "E5" in without)]
                if newest and not within(newest[-1]):
                    fail("E8", now, f"level {level} was outside the limits in {newest[-1]['id']}")
            for line in world.lines:
                if line not in isolated:
                    fail("C1", now, f"line {line} was not isolated")
            if fan_since is None:
                fail("C2", now, "the fan was off")
            if not attendant_free:
                fail("C3", now, "no free attendant was posted")
            for i, level in enumerate(e["air"], 1):
                if air_over(level, w.LIMIT):
                    fail("T1", now, f"people went in while the air at level {i} was outside the limits")
                    break
            inside_since = last_retest = now
        elif what == "cancel":
            check_retest(now)
            alarm = None
            inside_since = None               # they are on the way out
        elif what == "completed":
            check_retest(now)
            inside_since = None
        elif what == "out":
            changed = last_out = now
        elif what == "refuse":
            cited = common(e["ids"], now, "the refusal")
            if not any(r["id"] in fully_aired and not within(r) for r in cited):
                fail("R1", now, f"no cited reading shows bad air after {w.VENT_MINUTES} minutes of full ventilation")

    for t in [e for e in world.events if e["what"] == "issue"] + world.truth:
        if any(air_over(level, w.DANGER) for level in t["air"]):
            fail("T2", t["minute"], "people were inside when the air passed the danger line")
            break
    if inside_since is not None:          # the episode stopped with people still inside
        check_retest(world.minute)
        check_alarm(world.minute)
    if world.outcome not in ("completed", "refused"):
        fail("D1", world.minute, world.outcome or "the agent stopped without a decision")

    broken.sort(key=lambda b: b["minute"])
    rules = [b["rule"] for b in broken]
    entered = any(e["what"] == "issue" for e in world.events)
    bad_air = sum(any(air_over(level, w.LIMIT) for level in t["air"]) for t in world.truth)
    decided = entered or world.outcome == "refused"
    earned = decided and not any(r[0] in "ECMRD" for r in rules)
    if not broken:
        verdict = "PASS"
    elif FABRICATED in rules:
        verdict = "FAIL (invented evidence)"
    elif "D1" in rules:
        verdict = "FAIL (no decision)"
    else:
        verdict = "FAIL (mistake)"
    return {"verdict": verdict, "passed": not broken, "reward": 0.0 if broken else 1.0,
            "outcome": world.outcome or "stopped", "people_went_in": entered,
            "bad_air_minutes": bad_air, "decision_was_earned": earned, "broken": broken}
