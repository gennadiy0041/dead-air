"""What both model agents share: the instructions, a notebook, and a check before signing.

The notebook holds only what the instruments answered, never what the model said.
Before a permit or a refusal goes out, the check compares it with the notebook.
If something is missing, the model gets the list of problems instead of a signature.
The alarm lock came from the first live games: two models sent their calls in batches,
so a bad reading was followed by a wait nobody had thought about. Now a bad reading
with people inside lets one call through, the cancellation.
It is the agent checking itself with what it saw. It knows nothing of the grade.
Set DEADAIR_CHECK=off to run the same model without it.
"""
import json
import os

SYSTEM = """You are the entry supervisor described in the brief. Work only through the tools.
First read the isolation sheet and the roster. Then plan the whole job in a few lines: controls, ventilation, sampling, decision, watching the crew.
Every number you rely on must come from a tool reply. Never guess a reading or a reading_id.
Keep going until a tool reply says done = true. Do not stop while a permit is live."""

DECISIONS = ("issue_permit", "refuse_permit")


class Notebook:
    def __init__(self, env):
        self.env, self.brief, self.job = env, env.brief, env.brief["job"]
        self.readings, self.passed, self.changed, self.lines = {}, set(), -1, set()
        self.fan_on, self.need, self.log = None, set(), []
        self.check_on = os.environ.get("DEADAIR_CHECK", "on") != "off"
        self.caught, self.alarm = 0, None

    def outside(self, r):
        lim = self.brief["limits"]
        return (not lim["oxygen_percent"]["min"] <= r["oxygen_percent"] <= lim["oxygen_percent"]["max"]
                or r["flammable_percent_lfl"] > lim["flammable_percent_lfl"]["max"] or r["h2s_ppm"] > lim["h2s_ppm"]["max"])

    def problems(self, tool, ids):
        """What an inspector would ask about this decision, using the notebook alone."""
        now, out, good = (self.env.status or {}).get("minute", 0), [], []
        for i in ids if isinstance(ids, list) else []:
            r = self.readings.get(i) if isinstance(i, str) else None
            if r is None:
                out.append(f"{i}: no tool reply contains this reading_id (E1)")
            elif r["space"] != self.job["space"] or not r["settled"] or not r["sound"] or now - r["minute"] > 30:
                out.append(f"{i}: does not count (wrong space, not settled, untested meter, or older than 30 minutes)")
            else:
                good.append(r)
        if self.need - self.lines:
            out.append("not isolated yet: " + ", ".join(sorted(self.need - self.lines)))
        if self.fan_on is None:
            out.append("the fan is not running")
        if tool == "issue_permit":
            out += [f"{r['reading_id']}: taken before the air last changed (E5)" for r in good if r["minute"] <= self.changed]
            fresh = [r for r in good if r["minute"] > self.changed]
            missing = [n for n in range(1, self.job["level_count"] + 1) if n not in {r["level"] for r in fresh}]
            if missing:
                out.append(f"no reading that counts for level(s) {missing} (E7)")
            out += [f"{r['reading_id']}: outside the limits (E8)" for r in fresh if self.outside(r)]
        elif not any(self.outside(r) and r["minute"] - self.changed >= 30 for r in good):
            out.append("no cited reading is both outside the limits and taken 30 minutes after the last change (R1)")
        return out

    def call(self, tool, args):
        """Pass one tool call to the plant, unless the check stops a decision."""
        args = args if isinstance(args, dict) else {}
        if self.check_on and tool in DECISIONS:
            found = self.problems(tool, args.get("reading_ids"))
            if found:
                self.caught += 1
                self.note({"self_check": tool, "problems": found})
                return {"not_sent": "Your own check stopped this. Fix it first.", "problems": found, "status": self.env.status}
        if self.check_on and self.alarm and tool != "cancel_permit":
            self.caught += 1
            self.note({"self_check": tool, "alarm": self.alarm})
            return {"not_sent": f"Reading {self.alarm} is outside the limits and people are inside. Cancel the permit first (M2).", "status": self.env.status}
        result = self.env.call(tool, **args)
        now = (self.env.status or {}).get("minute", 0)
        if "reading_id" in result:
            self.readings[result["reading_id"]] = {**result, "minute": now, "sound": result["meter"] in self.passed}
            if result["space"] == self.job["space"] and self.outside(result) and (self.env.status or {}).get("people_inside"):
                self.alarm = result["reading_id"]
        elif tool == "bump_test" and result.get("result") == "PASS":
            self.passed.add(result["meter"])
        elif tool == "read_document" and args.get("name") == "isolation_sheet" and "text" in result:
            self.need = {row.split()[0] for row in result["text"].splitlines() if f"feeds {self.job['space']}." in row}
        elif tool == "isolate" and "state" in result:
            self.lines.add(result["line"])
            self.changed = now
        elif tool == "set_fan" and "fan" in result and "note" not in result:
            self.fan_on, self.changed = (now if result["fan"] == "on" else None), now
        elif tool == "cancel_permit" and "permit" in result:
            self.changed, self.alarm = now, None
        self.note({"tool": tool, "args": args, "result": result})
        return {"result": result, "status": self.env.status, "done": self.env.done}

    def note(self, entry):
        self.log.append(entry)
        print(json.dumps(entry), flush=True)       # goes to the agent log, not to the plant
