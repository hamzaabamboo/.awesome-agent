# Memory guard

Ends the one job that is about to freeze the Mac. macOS moves memory that doesn't fit into swap files on the disk; when these fill the disk, the screen freezes and the Mac restarts (December 21, 22, 24 and 26, 2026). A plain Python script that launchd starts at login and brings back when it dies. It needs no agent, no T3 and no network.

`install.sh` turns it on for one Mac, `install.sh --remove` turns it off. `guard.py --show` prints memory, disk and the biggest jobs now, and ends nothing.

## When it acts

It looks every 2 seconds and ends a job when one of these is true:

- Swap grew by 1 GB or more in 45 seconds, and growing that much again would leave less than 2 GB of disk.
- Less than 2 GB of disk is left with 4 GB of swap or more, and it is still getting worse.
- Swap is above 14 GB and still growing.
- Free disk fell by 1 GB or more in 45 seconds without swap to blame, and the same again would leave less than 2 GB. This ends only a job of 8 GB or more, because the program that writes may be a small, harmless copy. ImageMagick, for example, moves its working data to disk above 16 GB.

A lot of swap alone is no reason: normal days here reach 8 to 12 GB. Replayed over 3,803 logged minutes (December 23 to 26), these limits act only while the disk is nearly full, and on December 26 at 11:13:03, seven minutes before the freeze.

## What it ends

- **A job** is everything a session started with one command, up to the session itself, or a test browser with all its processes. Sizes are added up per job.
- **The biggest job goes first:** paused at once, asked to quit, then ended after 2 seconds. If things still get worse 15 seconds later, the next one goes. Jobs under 1 GB are left alone.
- **Installs, uploads, migrations and tools typed into a terminal** count as a third of their size, so they go only when they are clearly the cause.
- **Never:** apps with a window, the claude and codex processes of sessions, databases, Docker, system services (except `VTDecoderXPCService`, which decodes video for other programs and took 32 GB on December 21), and the services in this folder.

The session that started the job gets one message through `t3 thread send`; when it is settled or unknown, the Receptionist gets it.

## Files

`~/.local/state/memory-guard/`: `guard.log` (`CLOSE` when it gets tight, `ENDED`, `NOTHING-TO-END`, `TOLD`), `status.json` (written every 20 seconds, so an old time means that the guard is not running), `errors.log`.

Check: `/usr/bin/python3 tests/test_memory_guard.py`.
