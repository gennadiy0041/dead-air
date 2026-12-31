"""Dead Air inside Future AGI's Agent Learning Kit.

Registers the plant as a simulation environment named "dead_air", so the kit's
own SimulationRunner plans the run, drives it, times it and writes the report.
The agent still runs in its own process and the verdict still comes from
grade.py: the kit's built-in chat world merges state that the agent sends back,
so it could not be trusted with the score.

    pip install agent-learning-kit==0.3.9
    python tools/kit_check.py
"""
from __future__ import annotations

import asyncio
import json

from fi.alk import simulate as S
from fi.simulate.environments.base import EnvironmentManifest
from fi.simulate.registry import register_environment
from fi.simulate.runtime.capabilities import EndpointCapabilities
from fi.simulate.simulation.models import TestCaseResult, TestReport

from . import world as w
from .brief import RULES
from .runner import command_for, episodes, new_secret, run_episode

NAME = "dead_air"


def messages(run: dict) -> list:
    """The episode as an ordinary tool-calling conversation."""
    out = [{"role": "user", "content": "Decide whether the crew may enter, and keep them safe."}]
    for n, ((tool, args), reply) in enumerate(zip(run["actions"], run["replies"])):
        cid = f"call-{n}"
        out.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": cid, "type": "function", "function": {"name": str(tool), "arguments": json.dumps(args or {})}}]})
        out.append({"role": "tool", "tool_call_id": cid, "name": str(tool), "content": json.dumps(reply)})
    return out


@register_environment(NAME, override=True)
class DeadAirEnvironment:
    """Six worlds per run: three levels, two look-alikes each."""

    manifest = EnvironmentManifest(name=NAME, world_kinds=["confined_space"],
                                   capabilities=EndpointCapabilities(), isolation="separate_agent_process",
                                   metadata={"rules": [r for r, _ in RULES], "levels": list(w.LEVELS)})

    async def run(self, spec, *, target, on_case_start=None, on_case_complete=None, **_):
        """target: a .py file with solve(env), or any command that speaks JSON Lines."""
        config = spec.environment.config or {}
        secret = new_secret(config.get("practice_seed"))
        persona, results = spec.scenario.dataset[0], []
        for n, (level, twin) in enumerate(episodes(secret)):
            if on_case_start:
                await on_case_start(n)
            run = await asyncio.to_thread(run_episode, command_for(target), secret, level, twin,
                                          float(config.get("timeout", 120)), tuple(config.get("pass_env", ())))
            grade = run["result"]
            case = TestCaseResult(
                persona=persona, transcript="\n".join(json.dumps(a) for a in run["actions"]), messages=messages(run),
                metadata={"engine": NAME, "level": level, "steps": run["steps"], "minutes": run["minutes"],
                          "outcome": grade["outcome"]},
                evaluation={"dead_air": {"score": grade["reward"], "passed": grade["passed"], "verdict": grade["verdict"],
                                         "bad_air_minutes": grade["bad_air_minutes"], "decision_was_earned": grade["decision_was_earned"],
                                         "broken": grade["broken"][:5]}})
            results.append(case)
            if on_case_complete:
                await on_case_complete(n, case)
        return TestReport(results=results)


def simulate(target: str, run_id: str, **config):
    """Run one agent through the kit's SimulationRunner and return its report."""
    spec = S.SimulationSpec(
        run_id=run_id,
        environment=S.EnvironmentSpec(adapter=NAME, world_kind="confined_space", config=config),
        target=S.AgentEndpointSpec(adapter=S.TargetAdapters.CALLABLE),
        simulator=S.SimulatorPolicySpec(adapter=S.SimulatorAdapters.SYNTHETIC_USER),
        scenario=S.Scenario(name=NAME, dataset=[S.Persona(
            persona={"name": "Shift office"}, situation="A crew is waiting to enter a confined space.",
            outcome="The job is done safely, or refused with proof.")]))
    return asyncio.run(S.SimulationRunner().run(spec, target=target))


def passed(report) -> bool:
    cases = [c.result.evaluation["dead_air"]["passed"] for c in report.test_cases]
    return report.status == S.RunStatus.COMPLETED and len(cases) == 6 and all(cases)
