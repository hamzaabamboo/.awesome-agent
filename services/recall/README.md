# Memory and code search

Two searches over this machine's own data. Nothing leaves the machine, and nothing runs between searches.

| File | What it does |
|---|---|
| `past.py` | Finds what the user said or decided before, in Claude Code, Codex and T3 Code, newest first. |
| `find_code.py` | Finds code in all projects at once, definitions first. |
| `server.py` | Gives both to agents (MCP over stdin and stdout) and to the T3 frontend (local web requests). |
| `install.sh` | Makes the key, builds both indexes and turns the local web service on. `--remove` turns it off. |
| `common.py` | The folders that may be read, and the removal of secrets. |

## Use

- Agents in T3 Code: add an MCP server named `recall` with the command `/usr/bin/python3` and the path of `server.py`.
- The T3 frontend: `install.sh --frontend <build folder>` writes the address and the key next to the build.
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

Checks: `python3 tests/test_recall.py`, on made-up data.
