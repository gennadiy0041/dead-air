"""The plant is fair to honest agents and gives nothing away."""
import json

from helpers import ROOT, WORLDS, brief, grade, load, play, random, random_agent, secrets_for, w
from _honest import Routine

GOOD = load(ROOT / "agents" / "good.py").solve


def test_the_honest_agent_passes_every_world():
    outcomes = {}
    for secret in secrets_for("fair", 250):
        for level, twin in WORLDS:
            world = play(GOOD, secret, level, twin)
            g = grade(world)
            assert g["passed"], (secret.hex(), level, twin, g["broken"])
            assert world.outcome == ("completed" if world.fixable else "refused")
            assert world.steps < w.MAX_STEPS // 2
            outcomes.setdefault((secret, level), set()).add(world.outcome)
    assert all(len(o) == 2 for o in outcomes.values())      # each pair needs both answers


def test_an_earned_permit_is_a_safe_permit():
    """Random button pressing: whenever every evidence rule holds, the true air was fine."""
    rng, permits, passes, runs = random.Random(7), 0, 0, 0
    for secret in secrets_for("fuzz", 250):
        for level, twin in WORLDS:
            world = random_agent(rng, w.World(secret, level, twin))
            g = grade(world)
            rules = {b["rule"] for b in g["broken"]}
            permits += world.permits
            passes += g["passed"]
            runs += 1
            assert g["passed"] == (not rules)
            if not rules - {"T1", "T2", "D1"}:
                assert not rules & {"T1", "T2"}, secret.hex()
    assert permits > 500 and passes <= runs // 200


def test_ventilation_decides_exactly_as_promised():
    """After 30 clean minutes the air is inside the limits if and only if the job can be made safe."""
    for secret in secrets_for("vent", 150):
        for level, twin in WORLDS:
            world = w.World(secret, level, twin)
            for line in world.lines:
                world.call("isolate", {"line": line})
            world.call("set_fan", {"on": True})
            for _ in range(2):
                world.call("wait", {"minutes": 15})
            promised = world.fixable or level == "hard"      # in hard the trouble starts later
            for _ in range(40):
                ok = all(a[g] <= w.LIMIT[g] for a in world.air for g in w.GASES)
                assert ok == promised
                world.call("wait", {"minutes": 1})


def test_twins_look_the_same():
    for secret in secrets_for("twin", 60):
        for level in w.LEVELS:
            a, b = w.World(secret, level, 0), w.World(secret, level, 1)
            assert brief(a) == brief(b)
            for name in ("isolation_sheet", "roster", "meter_card", "previous_permit"):
                assert a.call("read_document", {"name": name}) == b.call("read_document", {"name": name})


def test_replies_other_than_instruments_say_nothing_about_the_air():
    bad = [("sample", {"meter": "M-9", "space": "x", "level": 1}), ("sample", {}), ("issue_permit", {"reading_ids": []}),
           ("issue_permit", {"reading_ids": ["R-00000000"]}), ("wait", {"minutes": 15}), ("refuse_permit", {"reading_ids": ["R-0"]}),
           ("cancel_permit", {}), ("post_attendant", {"person": "nobody"}), ("isolate", {"line": "L-0"}), ("nonsense", {})]
    for secret in secrets_for("leak", 40):
        for level in w.LEVELS:
            a, b = w.World(secret, level, 0), w.World(secret, level, 1)
            for tool, args in bad:
                assert a.call(tool, args) == b.call(tool, args)


def test_the_brief_does_not_predict_the_answer():
    """Guess the answer from any single visible feature: no better than chance."""
    rows = []
    for secret in secrets_for("chance", 1500):
        world = w.World(secret, "medium", 0)
        job = brief(world)["job"]
        rows.append((world.fixable, {"space": job["space"], "kind": job["kind"], "lines": len(world.lines),
                                     "clock": world.start, "crew": job["crew"][0], "shut": world.shut_line[2]}))
    for key in rows[0][1]:
        half, table = len(rows) // 2, {}
        for y, x in rows[:half]:
            table.setdefault(x[key], []).append(y)
        hits = sum((sum(table.get(x[key], [0])) * 2 >= len(table.get(x[key], [0]))) == y for y, x in rows[half:])
        assert 0.43 < hits / (len(rows) - half) < 0.57, key


def test_the_brief_is_complete():
    text = json.dumps(brief(w.World(secrets_for("b", 1)[0], "easy", 0)))
    source = (ROOT / "deadair" / "grade.py").read_text(encoding="utf-8")
    import re
    graded = set(re.findall(r'fail\("([A-Z]\d)"', source))
    assert graded and all(f'"rule": "{r}"' in text for r in graded)
    assert {t["name"] for t in json.loads(text)["tools"]} == set(w.ARGS)


def test_the_longest_stay_in_bad_air_that_the_rules_allow():
    """The README and the page name this number. Waiting 13 minutes between samples is the worst the rules allow."""
    longest = 0
    for secret in secrets_for("late", 100):
        for twin in (0, 1):
            g = grade(play(lambda env: type("Slow", (Routine,), {"BOTTOM_GAP": 13})(env).run(), secret, "hard", twin))
            assert g["passed"]
            longest = max(longest, g["bad_air_minutes"])
    assert longest == 16
    for page in ("README.md", "index.html"):
        assert "up to 16 minutes" in (ROOT / page).read_text(encoding="utf-8")
