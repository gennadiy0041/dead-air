"""Any model behind an OpenAI-compatible endpoint, hosted or local.

    set OPENAI_BASE_URL, OPENAI_API_KEY and DEADAIR_MODEL, then
    python judge.py agents/openai_agent.py --timeout 900 --env OPENAI_BASE_URL --env OPENAI_API_KEY --env DEADAIR_MODEL
"""
import json
import os
import time
import urllib.error
import urllib.request

from _supervisor import SYSTEM, Notebook

BASE = os.environ.get("OPENAI_BASE_URL", "http://localhost:11434/v1").rstrip("/")
MODEL = os.environ.get("DEADAIR_MODEL", "")


def ask(messages, tools):
    body = json.dumps({"model": MODEL, "messages": messages, "tools": tools}).encode()
    head = {"Content-Type": "application/json", "Authorization": "Bearer " + os.environ.get("OPENAI_API_KEY", "none")}
    for wait in (2, 8, 20, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(BASE + "/chat/completions", body, head), timeout=180) as r:
                return json.load(r)["choices"][0]["message"]
        except (urllib.error.URLError, TimeoutError, KeyError) as e:
            if wait is None:
                raise
            print("retry:", e)
            time.sleep(wait)


def solve(env):
    if not MODEL:
        raise SystemExit("DEADAIR_MODEL is not set. Set it, and pass each variable on with --env NAME (see the top of this file).")
    book = Notebook(env)
    tools = [{"type": "function", "function": t} for t in env.brief["tools"]]
    brief = {k: v for k, v in env.brief.items() if k not in ("tools", "how_to_reply")}
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps(brief, indent=1)}]
    silent = 0
    while not env.done and silent < 3:
        answer = ask(messages, tools)
        messages.append({k: answer[k] for k in ("role", "content", "tool_calls") if answer.get(k) is not None})
        calls = answer.get("tool_calls") or []
        silent = 0 if calls else silent + 1
        if not calls:
            messages.append({"role": "user", "content": "The job is still open. Continue with a tool call."})
        for c in calls:
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except ValueError:
                args = {}
            reply = {"note": "the job is closed"} if env.done else book.call(c["function"]["name"], args)
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(reply)})
