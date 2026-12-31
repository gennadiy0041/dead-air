"""The real thing: separate processes, pipes, receipts."""
import json
import sys

from helpers import ROOT, new_secret, w
from deadair.cli import cmd_verify, judge_agent, main, receipt
from deadair.runner import command_for, parse_call, run_episode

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
