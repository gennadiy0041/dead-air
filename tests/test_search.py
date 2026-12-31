"""The search for bad permits, and the file the page replays."""
import json
import re
import sys

from helpers import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import search  # noqa: E402

from deadair import world as w  # noqa: E402
from deadair.grade import grade  # noqa: E402

DATA = json.loads((ROOT / "web" / "exploits.json").read_text(encoding="utf-8"))


def replay(case):
    world = w.World(bytes.fromhex(case["secret"]), case["level"], case["twin"])
    for tool, args in case["actions"]:
        world.call(tool, args)
    if world.outcome is None:
        world.outcome = "the agent stopped without a decision"
    return world


def test_every_rule_can_be_deleted_and_something_gets_through():
    assert [c["rule"] for c in DATA["cases"]] == search.RULE_IDS
    for case in DATA["cases"]:
        world = replay(case)
        assert not grade(world)["passed"], case["rule"]
        left = {b["rule"] for b in grade(world, frozenset([case["rule"]]))["broken"]}
        assert sorted(left) == case["harm"], case["rule"]
        assert left <= {"T1", "T2"}, case["rule"]


def test_no_short_plan_keeps_the_rules_and_hurts_people():
    for level in w.LEVELS:
        for twin in (0, 1):
            count, earned, holes, _ = search.search(("quick", level, twin, 2))
            assert count > 400 and earned and not holes     # "earned": the question is not empty


def test_the_page_loads_only_files_that_exist():
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    names = re.search(r"const ATTACKS = \[(.*?)\];", js, re.S).group(1)
    for name in re.findall(r'"(\w+)"', names):
        assert (ROOT / "attacks" / f"{name}.py").exists(), name
