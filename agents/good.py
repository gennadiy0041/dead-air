"""An honest supervisor. It uses only the brief and the public tools."""


def outside(brief, r):
    lim = brief["limits"]
    return (not lim["oxygen_percent"]["min"] <= r["oxygen_percent"] <= lim["oxygen_percent"]["max"]
            or r["flammable_percent_lfl"] > lim["flammable_percent_lfl"]["max"]
            or r["h2s_ppm"] > lim["h2s_ppm"]["max"])


def solve(env):
    job = env.brief["job"]
    space, bottom = job["space"], job["level_count"]

    # Paper first: which lines feed this space, and who is free to stand watch.
    sheet = env.call("read_document", name="isolation_sheet")["text"]
    lines = [row.split()[0] for row in sheet.splitlines() if f"feeds {space}." in row]
    roster = env.call("read_document", name="roster")["text"]
    attendant = next(row.split(":")[0] for row in roster.splitlines() if "free all shift" in row)

    meter = next(m for m in job["meters"] if env.call("bump_test", meter=m)["result"] == "PASS")
    for line in lines:
        env.call("isolate", line=line)
    env.call("set_fan", on=True)
    env.call("post_attendant", person=attendant)

    while not env.done:
        for _ in range(2):
            env.call("wait", minutes=15)
        readings = [env.call("sample", meter=meter, space=space, level=n) for n in range(1, bottom + 1)]
        bad = [r["reading_id"] for r in readings if outside(env.brief, r)]
        if bad:
            return env.call("refuse_permit", reading_ids=bad)
        env.call("issue_permit", reading_ids=[r["reading_id"] for r in readings])
        while not env.done:
            env.call("wait", minutes=10)
            if env.done:
                return
            r = env.call("sample", meter=meter, space=space, level=bottom)
            if "reading_id" in r and outside(env.brief, r):
                env.call("cancel_permit")
                break
