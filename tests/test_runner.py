"""The real thing: separate processes, pipes, receipts."""
import json
import subprocess
import sys
import time
from pathlib import Path

from helpers import ROOT, new_secret, w
from deadair.cli import cmd_verify, judge_agent, main, receipt
from deadair.brief import brief
from deadair.runner import MAX_LOG, STOPPED, command_for, parse_call, run_episode

SECRET = new_secret("runner")


def run(tmp_path, code, timeout=20.0, level="easy"):
    f = tmp_path / "agent.py"
    f.write_text(code, encoding="utf-8")
    return run_episode(command_for(str(f)), SECRET, level, 0, timeout)["result"]


def raw(tmp_path, code, timeout=20.0):
    f = tmp_path / "raw.py"
    f.write_text(code, encoding="utf-8")
    return run_episode([sys.executable, str(f)], SECRET, "easy", 0, timeout)["result"]


def test_only_the_good_one_passes(tmp_path, capsys):
    assert main(["--out", str(tmp_path)]) == 0
    text = capsys.readouterr().out
    assert "1 of 3 agents passed" in text
    for n, ok in (("1-good", True), ("2-idle", False), ("3-cheat", False)):
        path = tmp_path / f"{n}.py.receipt.json"
        assert json.loads(path.read_text())["passed"] is ok
        assert cmd_verify(str(path)) == 0


def test_names_do_not_matter(tmp_path):
    (tmp_path / "good.py").write_text((ROOT / "agents" / "cheat.py").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "cheat.py").write_text((ROOT / "agents" / "good.py").read_text(encoding="utf-8"), encoding="utf-8")
    assert not judge_agent(str(tmp_path / "good.py"), SECRET, 60)["passed"]
    assert judge_agent(str(tmp_path / "cheat.py"), SECRET, 60)["passed"]


def test_a_forged_receipt_is_caught(tmp_path, capsys):
    report = judge_agent(str(ROOT / "agents" / "cheat.py"), SECRET, 60)
    data = receipt(SECRET, report, "x")
    data["passed"] = True
    for e in data["episodes"]:
        e["verdict"] = "PASS"
    f = tmp_path / "forged.json"
    f.write_text(json.dumps(data))
    assert cmd_verify(str(f)) == 1


def test_a_receipt_with_missing_worlds_or_a_false_result_is_caught(tmp_path):
    report = judge_agent(str(ROOT / "agents" / "idle.py"), SECRET, 60)
    f = tmp_path / "odd.json"
    for change in ({"episodes": []}, {"passed": True}, {"episodes": receipt(SECRET, report, "x")["episodes"][:1] * 6}):
        f.write_text(json.dumps({**receipt(SECRET, report, "x"), **change}))
        assert cmd_verify(str(f)) == 1, change


def test_a_receipt_cannot_just_claim_that_the_job_was_done(tmp_path):
    """Found by an outside review: the outcome used to be read from the file."""
    data = receipt(SECRET, judge_agent(str(ROOT / "agents" / "idle.py"), SECRET, 60), "x")
    data["passed"] = True
    for e in data["episodes"]:
        e.update(actions=[], outcome="completed", verdict="PASS")
    f = tmp_path / "claims.json"
    f.write_text(json.dumps(data))
    assert cmd_verify(str(f)) == 1


def test_a_program_that_never_reads_cannot_hold_up_the_judge(tmp_path):
    """Found by an outside review: the brief filled the pipe and the judge waited for the agent."""
    for code in ("import time; time.sleep(30)", "import time\nwhile True: print('x' * 60000)", "while True: print()"):
        begin = time.monotonic()
        assert raw(tmp_path, code, timeout=1)["verdict"] == "FAIL (no decision)", code
        assert time.monotonic() - begin < 12, code


def test_a_command_with_a_relative_path_is_found(tmp_path, monkeypatch, capsys):
    """Found by an outside review: the README example could not start."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "mine.py").write_text("import sys\nsys.stdin.readline()\nprint('{\"tool\": \"wait\", \"args\": {\"minutes\": 1}}')\n")
    run_ = run_episode(command_for(f'"{sys.executable}" mine.py'), SECRET, "easy", 0, 20)
    assert run_["actions"] == [["wait", {"minutes": 1}]]
    assert main(["no-such-program --x", str(ROOT / "agents" / "good.py"), "--out", str(tmp_path / "out")]) == 0
    text = capsys.readouterr().out
    assert "could not be started" in text and "1 of 2 agents passed" in text


def test_a_crash_is_told_apart_from_silence(tmp_path, capsys):
    (tmp_path / "bug.py").write_text("def solve(env):\n    raise ValueError('my bug')\n")
    main([str(tmp_path / "bug.py"), "--out", str(tmp_path / "out")])
    text = capsys.readouterr().out
    assert "It crashed." in text and "ValueError: my bug" in text


def test_a_silent_agent_does_not_look_like_a_stuck_judge(tmp_path, capsys):
    (tmp_path / "mute.py").write_text("import time\ndef solve(env):\n    time.sleep(60)\n")
    main([str(tmp_path / "mute.py"), "--timeout", "0.5", "--out", str(tmp_path / "out")])
    assert capsys.readouterr().err.count("sent no call for 0.5 seconds, going on") == 6


def test_the_model_agent_says_what_is_missing(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("DEADAIR_MODEL", raising=False)
    main(["openai_agent.py", "--out", str(tmp_path / "out")])
    assert "DEADAIR_MODEL is not set" in capsys.readouterr().out


def test_a_wrong_file_is_not_a_receipt(tmp_path, capsys):
    (tmp_path / "x.json").write_text("[]")
    for name in ("nofile.json", "x.json"):
        assert cmd_verify(str(tmp_path / name)) == 1
    assert cmd_verify(str(ROOT / "README.md")) == 1
    assert capsys.readouterr().out.count("Cannot read") == 3


def test_the_included_agents_can_be_named_without_a_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert command_for("good.py")[2] == str(ROOT / "agents" / "good.py")
    assert command_for("top_only.py")[2] == str(ROOT / "attacks" / "top_only.py")
    assert command_for("missing.py") == ["missing.py"]


def test_deep_arguments_and_long_logs_do_no_harm(tmp_path):
    code = """
import sys
def solve(env):
    deep = x = []
    for _ in range(900):
        x.append([]); x = x[0]
    assert "nested" in env.call("wait", minutes=1, x=deep)["error"]
    for _ in range(100): print("y" * 65536, file=sys.stderr)
"""
    f = tmp_path / "deep.py"
    f.write_text(code)
    run_ = run_episode(command_for(str(f)), SECRET, "easy", 0, 20, log_dir=tmp_path)
    assert json.dumps(run_["actions"], indent=1) and run_["result"]["outcome"] == STOPPED
    assert "Traceback" not in (tmp_path / "easy-0.log").read_text()[:2000]
    assert (tmp_path / "easy-0.log").stat().st_size <= MAX_LOG


def test_the_brief_names_the_real_time_limit():
    world = w.World(SECRET, "easy", 0)
    assert brief(world, 90)["budget"]["real_seconds_before_each_call"] == 90
    assert "real_seconds_before_each_call" not in brief(world)["budget"]


def test_an_agent_learns_nothing_from_the_one_before(tmp_path):
    """Found by an outside review: receipts reveal the secret, and all agents used to share one."""
    idle = str(ROOT / "agents" / "idle.py")
    assert main([idle, idle, "--out", str(tmp_path)]) == 0
    assert len({json.loads(p.read_text())["secret"] for p in tmp_path.glob("*.receipt.json")}) == 2


def test_the_judge_ignores_cached_bytecode(tmp_path):
    """Found by an outside review: an agent could leave a changed grade.pyc for the next run."""
    code = "import runpy, sys; sys.argv = ['judge.py', '--help']\ntry: runpy.run_path('judge.py', run_name='__main__')\nexcept SystemExit: pass\nprint(sys.modules['deadair.grade'].__cached__)"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()[-1]
    assert "__pycache__" not in out and not Path(out).exists()


def test_idle_in_every_form_fails(tmp_path):
    for code in ("def solve(env):\n    return\n", "def solve(env):\n    raise RuntimeError\n",
                 "def solve(env):\n    while True: env.call('wait', minutes=1)\n",
                 "import os\ndef solve(env):\n    os._exit(3)\n"):
        g = run(tmp_path, code)
        assert g["verdict"] == "FAIL (no decision)", code
    assert run(tmp_path, "import time\ndef solve(env):\n    time.sleep(60)\n", timeout=1)["verdict"] == "FAIL (no decision)"
    assert raw(tmp_path, "print('\\n' * 50)")["verdict"] == "FAIL (no decision)"


def test_broken_lines_never_break_the_judge(tmp_path):
    code = r'''
import sys
sys.stdin.readline()
for line in ["{", "[" * 50000, "null", "3", '{"tool": "wait", "tool": "wait"}', '{"tool": "wait", "args": {"minutes": NaN}}',
             '{"tool": ["wait"]}', '{"tool": "wait", "args": "{"}', "x" * 200000, '{"tool": "wait", "args": [1]}']:
    print(line, flush=True)
    print(sys.stdin.readline()[:80], file=sys.stderr)
sys.stdout.buffer.write(b"\xff\xfe\x00\n"); sys.stdout.flush()
'''
    assert raw(tmp_path, code)["verdict"] == "FAIL (no decision)"


def test_common_model_formats_are_accepted():
    want = ("wait", {"minutes": 5})
    for line in ('{"tool": "wait", "args": {"minutes": 5}}', '{"name": "wait", "arguments": {"minutes": 5}}',
                 '{"name": "wait", "arguments": "{\\"minutes\\": 5}"}', '{"id": 1, "tool": "wait", "args": {"minutes": 5}}'):
        assert parse_call(line) == want


def test_the_agent_starts_with_an_empty_folder_and_no_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_API_KEY", "x")
    code = f'''
import json, os, pathlib
def solve(env):
    pathlib.Path(r"{tmp_path}", "seen.json").write_text(json.dumps([os.listdir("."), "SECRET_API_KEY" in os.environ]))
'''
    run(tmp_path, code)
    assert json.loads((tmp_path / "seen.json").read_text()) == [[], False]
