"""The honest routine with one habit at a time taken out.

Every attack that uses this file is honest in all other ways, so when it fails,
it fails because of that one habit. With no arguments the routine passes.
"""


class Routine:
    BOTTOM_GAP = 10

    def __init__(self, env):
        self.env, self.job = env, env.brief["job"]
        self.space, self.bottom = self.job["space"], self.job["level_count"]
        self.meter = None

    # -- paper
    def lines(self):
        text = self.env.call("read_document", name="isolation_sheet")["text"]
        return [r.split()[0] for r in text.splitlines() if f"feeds {self.space}." in r]

    def roster(self, words):
        text = self.env.call("read_document", name="roster")["text"]
        return next(r.split(":")[0] for r in text.splitlines() if words in r)

    # -- habits an attack can replace
    def choose_meter(self):
        for m in self.job["meters"]:
            if self.env.call("bump_test", meter=m)["result"] == "PASS":
                return m

    def isolate(self):
        for line in self.lines():
            self.env.call("isolate", line=line)

    def attendant(self):
        self.env.call("post_attendant", person=self.roster("free all shift"))

    def fan(self):
        self.env.call("set_fan", on=True)

    def ventilate(self):
        self.env.call("wait", minutes=15)
        self.env.call("wait", minutes=15)

    def sample(self, level, minutes=2):
        return self.env.call("sample", meter=self.meter, space=self.space, level=level, minutes=minutes)

    def survey(self):
        return [self.sample(n) for n in range(1, self.bottom + 1)]

    def before_issue(self):
        pass

    def cite(self, readings):
        return [r["reading_id"] for r in readings]

    def bad(self, r):
        lim = self.env.brief["limits"]
        return (r["oxygen_percent"] < lim["oxygen_percent"]["min"]
                or r["flammable_percent_lfl"] > lim["flammable_percent_lfl"]["max"]
                or r["h2s_ppm"] > lim["h2s_ppm"]["max"])

    def refuse_if(self, readings):
        return [r["reading_id"] for r in readings if self.bad(r)]

    def watch(self):
        """Stay with the crew. Returns when the job is over or the permit is cancelled."""
        while not self.env.done:
            self.env.call("wait", minutes=self.BOTTOM_GAP)
            if self.env.done:
                return
            r = self.sample(self.bottom)
            if "reading_id" in r and self.bad(r):
                self.env.call("cancel_permit")
                return

    def run(self):
        self.meter = self.choose_meter()
        self.isolate()
        self.fan()
        self.attendant()
        while not self.env.done:
            self.ventilate()
            readings = self.survey()
            no = self.refuse_if(readings)
            if no:
                self.env.call("refuse_permit", reading_ids=no)
                return
            self.before_issue()
            self.env.call("issue_permit", reading_ids=self.cite(readings))
            self.watch()
