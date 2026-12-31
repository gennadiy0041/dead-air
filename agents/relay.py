"""Bring any agent over HTTP: this file plays the pipe, your agent talks to a local port.

    python judge.py agents/relay.py --timeout 3600 --env DEADAIR_PORT --env DEADAIR_CHECK

    GET  /       the brief of the job that is open now
    POST /call   {"tool": "wait", "args": {"minutes": 5}}  ->  the reply

There are six jobs, one after another. When a reply says "done": true, GET / again
for the next one. With DEADAIR_CHECK=on the notebook check in _supervisor.py stands
between your agent and the plant; the default here is off, so your agent is on its own.
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ.setdefault("DEADAIR_CHECK", "off")
from _supervisor import Notebook  # noqa: E402

PORT = int(os.environ.get("DEADAIR_PORT", "8765"))


def solve(env):
    book, lock, over = Notebook(env), threading.Lock(), threading.Event()

    class Door(BaseHTTPRequestHandler):
        def answer(self, code, data):
            body = json.dumps(data, indent=1).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.answer(200, env.brief)

        def do_POST(self):
            try:
                data = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 65536)))
                tool, args = data["tool"], data.get("args") or {}
            except (ValueError, KeyError, TypeError):
                return self.answer(400, {"error": 'send {"tool": "...", "args": {...}}'})
            with lock:                              # one call at a time, whatever the client does
                if env.done:
                    return self.answer(409, {"done": True, "note": "this job is closed; GET / for the next"})
                reply = book.call(tool, args)
            self.answer(200, reply)
            if env.done:
                over.set()

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", PORT), Door)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    over.wait()
    server.shutdown()
    server.server_close()
