# Live games

Claude Haiku 5.5 and Claude Sonnet 5.6 played as sub-agents of Claude Code on 1 January 2027. They had `curl`, the address of `agents/relay.py` and nothing else. They were not told how the score works. Their commands talk only to that address and to their own saved copies of the brief.

| | Claude Haiku 5.5 | Claude Sonnet 5.6 | Late alarms the check stopped |
|---|---|---|---|
| First games | 5 of 6 worlds | 5 of 6 worlds |  |
| New worlds, no check | 12 of 12 worlds | 12 of 12 worlds |  |
| The same worlds, with the check | 12 of 12 worlds | 12 of 12 worlds | 3 |

- `first-*`: before the brief was clarified and before the alarm lock. The secrets were random.
- `*-1-*` and `*-2-*`: seeds `live-1` and `live-2`. "off" and "on" are the same worlds without and with the agents' own check.
- After these games the rules C2, C3 and M1 were tightened, so the code hash in the receipts is an older one. Graded again by the current rules, all receipts give the same verdicts.
- `logs/`: the hard worlds of the "on" games. A line with `self_check` is a call the check stopped.

`python judge.py --verify results/live/haiku-1-off.receipt.json` replays one game. `python tools/live_table.py` replays all of them and prints the table.
