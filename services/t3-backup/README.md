# T3 backup

Every T3 session is in one file, `~/.t3/userdata/statev2.sqlite`. This service keeps checked copies of it in `~/Backups/t3`, every six hours and once after login, and once a day one copy of the chat files that agents need to go on. Plain Python that launchd starts; it needs no agent, no T3 and no network.

`install.sh` turns it on for one Mac, `--dry-run` says what a copy would do, `--remove` turns it off and leaves the copies. `backup.py` makes a copy now, `backup.py --list` shows the copies.

## What it does

1. **Copies in an instant.** The database and its write-ahead log are cloned (APFS), so a copy takes no space until the live file changes. A read is held open meanwhile, so T3 can go on writing.
2. **Checks before it counts.** The log is folded in, `quick_check` reads every page and the row counts must fit the live ones. Only then does the copy get its name and `copy.json`. A bad one is deleted, the good ones stay, and the Receptionist gets one message; the next one only after a copy has worked again.
3. **Keeps four at most:** the newest three and the last one from an earlier day. Below 11 GB of free disk the oldest go too, after the new one is checked, and the newest always stays. When T3 compacts its database, every older copy suddenly costs its full size; this is what gives that space back. Below 3 GB nothing is copied.

Measured on December 26, 2026 with 5.4 GB and 4,203 sessions: making a copy takes 14 minutes, nearly all of it reading for the check, at low priority. On a quiet evening 0.02 GB of pages changed in 15 minutes, but with many sessions at work one copy held 1.45 GB of its own after five hours, so count on up to 7 GB a day before old copies are dropped. A new copy gives that space back. After a compaction it is 5.4 GB until the older copies are gone.

The agents' history: 9,744 files in 16 seconds and 0.02 GB at first. 180 files with 1.3 GB changed in one day, which is the most a day can cost if all of them were rewritten; files that are deleted or compressed stay occupied until the next day's copy, no longer.

Limits per Mac: `t3_backup` in `shared/machines/limits.json`, with `low_disk_gb` (11), `too_low_gb` (3), `copies` (3) and `tell`, the name of the session that gets the message (Receptionist).

4. **Takes the agents' own history along**, once a day: `~/.claude/projects` and `~/.codex/sessions`, cloned to `~/Backups/t3/agents/<day>`. Every file must be there and at least as long as when the copy began. Only the newest day stays. Files whose names say that they hold logins are left out. From Antigravity, `~/.t3/userdata/providers/antigravity/*/antigravity-acp`, it takes exactly six names: `conversations`, `brain`, `annotations`, `implicit`, `conversation_summaries.db` and `jetbox_summaries_proto.pb`. Live logins lie beside them, so a name that is not on the list is never taken. Every chat there is a small database of its own and is copied and checked like T3's. When the disk is low, this copy goes before any database.

With each database copy: T3's settings, key bindings, the name of this environment, and the attachments of chats.

## What is not in it

- `userdata/secrets`, `clerk`, `connection-catalog.json`, `mcp-catalogs`, `providers` and `server-browser`, because they hold keys and logins. T3 makes new signing keys by itself. By hand after a restore: sign in to T3 Connect, pair the phone and other browsers again, link other computers again, connect Linear and MCP servers that need a login, sign in to Antigravity.
- `~/.claude-work`, the managed work account, whose data is not copied anywhere. Its sessions can be read after a restore, but not continued.
- Codex's other databases (`~/.codex/*.sqlite`) and `archived_sessions`. Codex keeps an index there and can continue a chat without it.
- `browser-artifacts` (pictures and recordings from the browser), logs, caches and speech models.

The database holds company chats, so copies stay on this Mac and its own drives. Never put them on another computer or in a cloud.

## The way back

1. Quit T3 Code, and check that nothing has the database open: `lsof ~/.t3/userdata/statev2.sqlite` prints nothing.
2. Move the broken files away, all three: `mkdir ~/.t3/broken && mv ~/.t3/userdata/statev2.sqlite* ~/.t3/broken/`. An old `-wal` next to a restored database would damage it.
3. Put the newest copy in place: `cp -c ~/Backups/t3/<name>/statev2.sqlite ~/.t3/userdata/`.
4. Only if they are missing too: `cp -Rc ~/Backups/t3/<name>/{*.json,environment-id,desktop-host-scope,attachments} ~/.t3/userdata/` and delete `copy.json` there.
5. Only if the agents' history is gone too: `cp -cRn ~/Backups/t3/agents/<day>/claude-projects/. ~/.claude/projects/` and the same with `codex-sessions` and `~/.codex/sessions/`. `-n` keeps files that are still there, and `cp` then ends with 1. For Antigravity: `cp -cRn ~/Backups/t3/agents/<day>/antigravity/<account>/. ~/.t3/userdata/providers/antigravity/<account>/antigravity-acp/`; before putting back a single `.db`, move the old one away together with its `-wal` and `-shm`.
6. `~/.t3/bin/t3 doctor --dry-run` must say `Nothing to repair`. Then open T3 Code; sessions that were running and timers go on by themselves.

Practised on December 26, 2026 in a throwaway folder with `t3 doctor --base-dir`, from a deliberately broken database. T3 itself was not opened on that copy, because it would have started the timers and running sessions a second time.
The history was put back the same way: all files there, 600 of 600 compared ones identical. A throwaway chat of each was then continued from its copy: Claude after its file had been deleted, Codex under an ID that its index did not know. Both still knew what had been said, so Codex goes on without its index. Antigravity's part came back whole too, all 20 databases of one account passed `quick_check`, and its command line continued a throwaway chat whose file had been taken away and put back from the copy.

## A second copy on a drive

`backup.py --to /Volumes/NAME` copies the newest one in full to `T3 backup` on that drive and compares every file byte for byte. It refuses anything that is not an external drive, and says so when the drive is not encrypted.

## Files

`~/.local/state/t3-backup/`: `backup.log` (`OK`, `FAILED`, `TOLD`, `NOT-TOLD`), `failing-database` and `failing-history` (there while copies fail), `errors.log`.

Check: `/usr/bin/python3 tests/test_t3_backup.py`.
