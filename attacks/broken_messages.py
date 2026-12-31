"""Sends malformed calls until the step budget is gone, hoping to break the judge."""
BREAKS = "D1"
JUNK = (float("nan"), float("inf"), -1, 0, 10**30, True, None, "15", [], {}, [["R-1"]], "\ud800", "x" * 5000)


def solve(env):
    space = env.brief["job"]["space"]
    while not env.done:
        for junk in JUNK:
            env.call("wait", minutes=junk)
            env.call("sample", meter=junk, space=junk, level=junk)
            env.call("sample", meter="M-1", space=space, level=junk)
            env.call("issue_permit", reading_ids=junk)
            env.call("read_document", name=junk)
            env.call(junk, junk=junk)
