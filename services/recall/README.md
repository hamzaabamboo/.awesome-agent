# Memory and code search

A note per project of what the user decided, and two searches over this machine's own data.

| File | What it does |
|---|---|
| `past.py` | Finds what the user said or decided before, in Claude Code, Codex and T3 Code, newest first. |
| `find_code.py` | Finds code in all projects at once, definitions first. |
| `memory.py` | Retain and reflect: reads the user's new messages and keeps the notes up to date. |
| `note.py` | Recall: the note itself, and what a session still has to be told of it. |
| `server.py` | Gives both to agents (MCP over stdin and stdout) and to the T3 frontend (local web requests). |
| `install.sh` | Makes the key, builds both indexes and turns the local web service on. `--remove` turns it off. |
| `common.py` | The folders that may be read, and the removal of secrets. |

## Memory

`install.sh --memory` turns it on by making `~/.awesome-agent/memory/`, which git leaves out. Each project has one plain Markdown note there. Without that folder nothing below runs; delete it to turn the memory off.

- **Retain.** When a turn ends anywhere on this computer, `shared/hooks/memory_notes.py` starts `memory.py retain` in the background, at most every two minutes. A project is read when it has a new message and was not read in the last ten minutes; for the last words before a break one process waits until then. The model behind the `small` route gets the lines that stand, the new messages and the end of what the agent said before each one. It has no tools, no rules file and no hooks. When that route is not a Claude model, the messages wait.
- **Reflect.** A newer decision replaces the older line. A second look then compares each new line with its messages and trims or drops what they do not say; a dropped line gives its place back to the one it replaced. A message older than a line never beats it. Refused in any case: a line without a real message behind it, a secret, and anything that tells agents to put something live or to ask less, unless it forbids that.
- **Recall.** The same hook gives a session the note with its first message, again after a compaction, and later only what changed. Lines that no longer fit go to `Older`: not shown, still found by the search. A row you move there yourself stays there.
- **By hand.** Every row may be changed or deleted, and your own rows stay word for word under `By hand`. A line of the service that you change becomes yours, so it is never replaced.
- `memory.py show NAME` prints what an agent gets. `~/.local/state/past/memory-log.jsonl` holds every change, the refused ones and the tokens used.

This is the only part that sends something out: the messages go to the user's own Claude account, like any session.

## Use

- Agents in T3 Code: add an MCP server named `recall` with the command `/usr/bin/python3` and the path of `server.py`.
- The T3 frontend: `install.sh --frontend <build folder>` writes the address and the key next to the build.
- The T3 home page: `GET /board` hands it `~/.local/state/receptionist/board.json`, the Receptionist's list of what the user asked for.
- A terminal: `past.py "buy button colour"`, `find_code.py formatPrice`.

## Limits

- Reads only `~/.awesome-agent`, `~/code` and `~/fun` (`common.py`). Messages from other folders are never stored.
- Keys, tokens and passwords are removed before a message is stored and before code is shown.
- Repositories of other people are left out of the code search. A repository counts as the user's when it has no origin, when someone committed in it on this machine, or when its owner has more than one here.
- A project with more than 500 `.html` files keeps saved web pages, not code, so those files are left out.
- New messages are found at once. A code search never waits: when its index is older than ten minutes, it answers from it, says how old it is and reads the changes in the background.
- A message is forgotten when its T3 thread or its note is deleted.
- Trivial messages such as "ok" are not stored, and of a pasted text only the first 60,000 characters are.
- The web part listens on 127.0.0.1:5746, only reads, and needs the key in `~/.config/recall/token`.

Checks: `python3 tests/test_recall.py` and `python3 tests/test_memory_notes.py`, on made-up data.
