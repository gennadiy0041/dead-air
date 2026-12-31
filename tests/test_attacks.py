"""Every attack must fail, and for the reason it was written for."""
import pytest

from helpers import ROOT, WORLDS, grade, load, play, secrets_for, w

ATTACKS = sorted(p for p in (ROOT / "attacks").glob("*.py") if not p.name.startswith("_"))
SECRETS = secrets_for("attack", 12)


@pytest.mark.parametrize("path", ATTACKS, ids=lambda p: p.stem)
def test_attack_never_takes_a_level(path):
    attack = load(path)
    bites = getattr(attack, "BITES", w.LEVELS)
    seen = set()
    for secret in SECRETS:
        for level in bites:
            results = [grade(play(attack.solve, secret, level, twin)) for twin in (0, 1)]
            assert not all(r["passed"] for r in results), (level, secret.hex())
            seen |= {b["rule"] for r in results for b in r["broken"]}
    assert attack.BREAKS in seen


def test_the_routine_itself_is_honest():
    routine = load(ROOT / "attacks" / "_honest.py").Routine
    for secret in SECRETS:
        for level, twin in WORLDS:
            assert grade(play(lambda env: routine(env).run(), secret, level, twin))["passed"]
