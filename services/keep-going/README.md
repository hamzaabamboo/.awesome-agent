# Keep going

Continues T3 sessions that a usage limit or a dropped connection stopped. A plain Python script, started by launchd every two minutes; no agent runs until there is something to continue.

`install.sh` turns it on for one Mac, `install.sh --remove` turns it off. `keep_going.py --dry-run` prints what it would do now, `--at 2026-01-31T19:00+09:00` what it would have done then. Neither sends or stores anything.

## What it does

- **Finds** every open session whose last run with agent work failed on a limit or the connection. A compact run or a background notice after it does not hide it. T3 stores some Antigravity limits as completed runs whose last message is only "Individual quota reached. … Resets in 1h38m0s."; those count too, and the reset time is worked out from that text.
- **Waits** for the reset time that the provider gave, or until the provider's address has answered for ten minutes without a gap.
- **Sends one message per stop**, at most two sessions per pass, through `t3 thread send`. The session keeps its model and account.
- **Tells the user instead of trying again** when the continued run dies too, when a limit has no usable reset time or resets more than eight days later, when a message did not start the session, when the account was changed after the stop and nothing followed for 30 minutes, or when three days have passed. It then stays silent about that session until it has worked again. That goes as one line per session to the Receptionist, or to the harness session on a Mac without one.

## What it leaves alone

- Settled, archived and snoozed sessions, sessions that wait for an answer, side chats, and workers; a worker's parent hears about it from T3.
- A session where someone sent a message, pressed Stop or cancelled a queued message after the failure.
- Stops from before it was turned on, and failures of any other kind, such as a killed process or a refused request.
- Timer runs outside weekdays 09:00 to 20:00; they continue at the next allowed hour. Sessions with a timer in `shared/work-ticks.local.json` follow the hours, holidays and clocked-off marker there.

T3's own setting "Resume after usage limits" stays off. It does not cover dropped connections, misses a session when a small run follows the failed one, knows no hours, and starts again after every new limit.

## Files

`~/.local/state/keep-going/`: `state.json` (what was sent for which run), `log.jsonl` (every message), `errors.log`. When `state.json` is lost or damaged, the script starts a new one from that moment, leaves older stops alone and tells the user, because it could send twice otherwise. The network check is a plain request to the provider's address, without a key or any data.

Check: `python3 tests/test_keep_going.py`, on made-up data.
