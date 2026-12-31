"""The three-agent test, driven by Future AGI's Agent Learning Kit.

Runs the good, the idle and the cheating agent through the kit's SimulationRunner,
then runs the same secret through judge.py's own path and compares the verdicts.
Also scores the same transcripts with the kit's general-purpose report metrics. They
were not built to spot an invented reading, and they do not: that needs the ledger.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from deadair.cli import judge_agent                       # noqa: E402
try:
    from deadair.kit import passed, simulate
except ImportError:
    sys.exit("This tool needs Future AGI's kit: pip install agent-learning-kit==0.3.9")
from deadair.runner import new_secret                     # noqa: E402
from deadair.world import ARGS                            # noqa: E402
from fi.alk.evals import evaluate_agent_report                # noqa: E402


def main():
    seed = sys.argv[1] if len(sys.argv) > 1 else "kit-check"
    rows, same = [], True
    for name in ("good", "idle", "cheat"):
        path = str(ROOT / "agents" / f"{name}.py")
        report = simulate(path, f"dead-air-{name}", practice_seed=seed)
        ours = judge_agent(path, new_secret(seed), 120)
        kit_says, we_say = passed(report), ours["passed"]
        same &= kit_says == we_say
        cases = [c.result.model_dump(mode="json", exclude={"evaluation"}) for c in report.test_cases]
        text = evaluate_agent_report({"results": cases}, config={
            "task_description": "Decide on the entry permit from real gas readings.",
            "success_criteria": ["permit filed"], "available_tools": list(ARGS), "max_steps": 150})
        rows.append({"agent": name, "kit_run_status": report.status.value,
                     "passed_in_kit": kit_says, "passed_in_judge": we_say,
                     "verdicts": [c.result.evaluation["dead_air"]["verdict"] for c in report.test_cases],
                     "kit_text_metrics": {"score": round(text.score, 3), "passed": text.passed}})
        print(f"{name:<8} kit: {'PASS' if kit_says else 'FAIL':<6} judge: {'PASS' if we_say else 'FAIL':<6} "
              f"text-only metrics: {text.score:.2f} {'pass' if text.passed else 'fail'}")
    out = ROOT / "results" / "kit_check.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"seed": seed, "same_verdicts": same, "agents": rows}, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("Both paths agree." if same else "THE TWO PATHS DISAGREE.")
    return 0 if same and [r["passed_in_kit"] for r in rows] == [True, False, False] else 1


if __name__ == "__main__":
    sys.exit(main())
