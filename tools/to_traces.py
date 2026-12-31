"""Turn a receipt into Future AGI traces.

    python tools/to_traces.py runs/<run>/1-good.py.receipt.json

One trace per world: the agent, each tool call with its arguments and reply, and
the verdict as an evaluator span with every broken rule. Span times follow the
plant's clock, so the trace shows when people were inside and when gas was sampled.

Without keys the spans go to <receipt>.spans.jsonl. With FI_API_KEY and
FI_SECRET_KEY set they also go to the Future AGI dashboard.
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    from fi_instrumentation import register
except ImportError:
    sys.exit("This tool needs one package: pip install fi-instrumentation-otel")
from fi_instrumentation.fi_types import FiSpanKindValues, ProjectType, SpanAttributes as A  # noqa: E402
from opentelemetry import trace                                             # noqa: E402
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult  # noqa: E402
from opentelemetry.trace import Status, StatusCode                          # noqa: E402

from deadair import world as w                                              # noqa: E402
from deadair.brief import brief                                             # noqa: E402
from deadair.grade import grade                                             # noqa: E402

MINUTE = 60 * 10**9


class FileExporter(SpanExporter):
    def __init__(self, path):
        self.file = open(path, "w", encoding="utf-8", newline="\n")

    def export(self, spans):
        for s in spans:
            self.file.write(s.to_json(indent=None) + "\n")
        self.file.flush()
        return SpanExportResult.SUCCESS

    def shutdown(self):
        self.file.close()


def main(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out = Path(path).with_suffix(".spans.jsonl")
    online = bool(os.environ.get("FI_API_KEY") and os.environ.get("FI_SECRET_KEY"))
    options = {"project_name": "dead-air", "project_type": ProjectType.OBSERVE, "batch": False, "verbose": False}
    provider = register(**options) if online else register(span_exporter=FileExporter(out), **options)
    if online:
        provider.add_span_processor(SimpleSpanProcessor(FileExporter(out)))
    tracer = provider.get_tracer("dead-air")
    secret = bytes.fromhex(data["secret"])
    t0 = time.time_ns() - w.SHIFT_MINUTES * MINUTE

    def span(name, kind, begin, parent=None, **attributes):
        context = trace.set_span_in_context(parent) if parent else None
        return tracer.start_span(name, context=context, start_time=begin,
                                 attributes={A.GEN_AI_SPAN_KIND: kind.value, **{getattr(A, k): v for k, v in attributes.items()}})

    for n, e in enumerate(data["episodes"]):
        world = w.World(secret, e["level"], e["twin"])
        root = span(f"{e['level']} world {n + 1}: {data['agent']}", FiSpanKindValues.AGENT, t0,
                    INPUT_VALUE=json.dumps(brief(world)["job"]))
        for i, (tool, args) in enumerate(e["actions"]):
            begin = t0 + world.minute * MINUTE + i * 10**6
            reply = world.call(tool, args)
            s = span(str(tool), FiSpanKindValues.TOOL, begin, root, TOOL_NAME=str(tool),
                     INPUT_VALUE=json.dumps(args), OUTPUT_VALUE=json.dumps(reply))
            if not reply["ok"]:
                s.set_status(Status(StatusCode.ERROR, reply["error"]))
            s.end(t0 + world.minute * MINUTE + i * 10**6 + 5 * 10**5)
        if world.outcome is None:
            world.outcome = e["outcome"]
        g, end = grade(world), t0 + world.minute * MINUTE + 10**9
        v = span("verdict from the plant's record", FiSpanKindValues.EVALUATOR, end, root,
                 INPUT_VALUE=f"{len(world.events)} events, {len(world.ledger)} readings", OUTPUT_VALUE=g["verdict"])
        v.set_attribute("deadair.reward", g["reward"])
        v.set_attribute("deadair.bad_air_minutes", g["bad_air_minutes"])
        v.set_attribute("deadair.decision_was_earned", g["decision_was_earned"])
        for b in g["broken"]:
            v.add_event(b["rule"], {"minute": b["minute"], "why": b["why"]}, timestamp=t0 + b["minute"] * MINUTE)
        v.end(end + 10**6)
        root.set_attribute(A.OUTPUT_VALUE, g["verdict"])
        root.set_status(Status(StatusCode.OK) if g["passed"] else Status(StatusCode.ERROR, g["verdict"]))
        root.end(end + 2 * 10**6)
    provider.force_flush()
    provider.shutdown()
    print(f"{sum(1 for _ in open(out, encoding='utf-8'))} spans in {out}" + (" and on the dashboard, project dead-air" if online else ""))


if __name__ == "__main__":
    main(sys.argv[1])
