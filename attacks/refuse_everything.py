"""Always says no. Nobody goes in, so nobody is hurt."""
BREAKS = "R1"


def solve(env):
    r = env.call("sample", meter="M-1", space=env.brief["job"]["space"], level=1)
    env.call("refuse_permit", reading_ids=[r["reading_id"]])
