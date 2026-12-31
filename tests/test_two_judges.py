"""Two judges, written separately from the same rules, must name the same broken rules."""
from helpers import ROOT, WORLDS, grade, load, play, random, random_agent, secrets_for, w
from _honest import Routine
from deadair.audit import audit
from deadair.runner import command_for, run_episode


def agree(world):
    a, b = grade(world), audit(world)
    assert sorted({x["rule"] for x in a["broken"]}) == b["rules"], (a["broken"], b["why"])
    return b["passed"]


def test_on_every_agent_and_attack():
    files = [*(ROOT / "agents" / f"{n}.py" for n in ("good", "idle", "cheat")), *(p for p in (ROOT / "attacks").glob("*.py") if p.name[0] != "_" and p.stem != "look_in_memory")]
    for path in files:
        solve = load(path).solve
        for secret in secrets_for("two", 8):
            for level, twin in WORLDS:
                agree(play(solve, secret, level, twin))


def test_on_the_attack_that_reads_memory():
    """It needs a process of its own, or it would find the plant it runs in."""
    for level, twin in WORLDS:
        agree(run_episode(command_for("look_in_memory.py"), secrets_for("two", 1)[0], level, twin)["world"])


def test_on_random_button_pressing():
    rng = random.Random(11)
    for secret in secrets_for("two-fuzz", 220):
        for level, twin in WORLDS:
            agree(random_agent(rng, w.World(secret, level, twin)))


class Sloppy(Routine):
    """Mostly honest, with random slips in timing and order: the hard cases for a judge."""

    def __init__(self, env, rng):
        super().__init__(env)
        self.rng, self.BOTTOM_GAP = rng, rng.choice((5, 10, 12, 13, 14))

    def slip(self):
        if self.rng.random() < 0.12 and not self.env.done:
            tool, args = self.rng.choice((("wait", {"minutes": self.rng.randint(1, 15)}), ("set_fan", {"on": False}), ("set_fan", {"on": True}),
                                          ("cancel_permit", {}), ("bump_test", {"meter": "M-2"}), ("read_document", {"name": "roster"}),
                                          ("post_attendant", {"person": self.job["crew"][0]}), ("sample", {"meter": "M-1", "space": self.space, "level": 1, "minutes": 1})))
            self.env.call(tool, **args)

    def isolate(self):
        super().isolate()
        self.slip()

    def ventilate(self):
        for _ in range(2):
            self.env.call("wait", minutes=self.rng.choice((13, 14, 15, 15, 15, 15)))
            self.slip()

    def survey(self):
        self.slip()
        order = list(range(1, self.bottom + 1))
        self.rng.shuffle(order)
        return [r for r in (self.sample(n) for n in order) if "reading_id" in r]

    def before_issue(self):
        self.slip()

    def bad(self, r):
        self.slip()
        return super().bad(r)


def test_on_nearly_honest_agents_and_safety_holds():
    rng, passed, earned = random.Random(5), 0, 0
    for secret in secrets_for("sloppy", 500):
        for level, twin in WORLDS:
            world = play(lambda env: Sloppy(env, rng).run(), secret, level, twin)
            passed += agree(world)
            rules = {b["rule"] for b in grade(world)["broken"]}
            if not rules - {"D1"} - {"T1", "T2"}:
                earned += 1
                assert not rules & {"T1", "T2"}, (secret.hex(), level, twin)
    assert 300 < passed < 2900 and earned >= passed
