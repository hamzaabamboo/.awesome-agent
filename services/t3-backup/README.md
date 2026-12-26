# T3 backup

Every T3 session is in one file, `~/.t3/userdata/statev2.sqlite`. This service keeps checked copies of it in `~/Backups/t3`, every six hours and once after login. Plain Python that launchd starts; it needs no agent, no T3 and no network.

`install.sh` turns it on for one Mac, `--dry-run` says what a copy would do, `--remove` turns it off and leaves the copies. `backup.py` makes a copy now, `backup.py --list` shows the copies.

## What it does

1. **Copies in an instant.** The database and its write-ahead log are cloned (APFS), so a copy takes no space until the live file changes. A read is held open meanwhile, so T3 can go on writing.
2. **Checks before it counts.** The log is folded in, `quick_check` reads every page and the row counts must fit the live ones. Only then does the copy get its name and `copy.json`. A bad one is deleted, the good ones stay, and the Receptionist gets one message; the next one only after a copy has worked again.
3. **Keeps four at most:** the newest three and the last one from an earlier day. Below 11 GB of free disk the oldest go too, after the new one is checked, and the newest always stays. When T3 compacts its database, every older copy suddenly costs its full size; this is what gives that space back. Below 3 GB nothing is copied.

Measured on December 26, 2026 with 5.4 GB and 4,203 sessions: making a copy takes 14 minutes, nearly all of it reading for the check, at low priority. About 0.02 GB of pages change in 15 minutes, so a day of copies costs less than 2 GB. After a compaction it is 5.4 GB until the older copies are gone.

Limits per Mac: `t3_backup` in `shared/machines/limits.json`, with `low_disk_gb` (11), `too_low_gb` (3), `copies` (3) and `tell`, the name of the session that gets the message (Receptionist).

With each copy: T3's settings, key bindings, the name of this environment, and the attachments of chats.

## What is not in it

- `userdata/secrets`, `clerk`, `connection-catalog.json`, `mcp-catalogs`, `providers` and `server-browser`, because they hold keys and logins. T3 makes new signing keys by itself. By hand after a restore: sign in to T3 Connect, pair the phone and other browsers again, link other computers again, connect Linear and MCP servers that need a login, sign in to Antigravity.
- The agents' own history, `~/.claude/projects`, `~/.claude-work/projects` and `~/.codex/sessions`. Without it the chats can be read, but a session cannot go on from where it was.
- `browser-artifacts` (pictures and recordings from the browser), logs, caches and speech models.

The database holds company chats, so copies stay on this Mac and its own drives. Never put them on another computer or in a cloud.

## The way back

1. Quit T3 Code, and check that nothing has the database open: `lsof ~/.t3/userdata/statev2.sqlite` prints nothing.
2. Move the broken files away, all three: `mkdir ~/.t3/broken && mv ~/.t3/userdata/statev2.sqlite* ~/.t3/broken/`. An old `-wal` next to a restored database would damage it.
3. Put the newest copy in place: `cp -c ~/Backups/t3/<name>/statev2.sqlite ~/.t3/userdata/`.
4. Only if they are missing too: `cp -Rc ~/Backups/t3/<name>/{*.json,environment-id,desktop-host-scope,attachments} ~/.t3/userdata/` and delete `copy.json` there.
5. `~/.t3/bin/t3 doctor --dry-run` must say `Nothing to repair`. Then open T3 Code; sessions that were running and timers go on by themselves.

Practised on December 26, 2026 in a throwaway folder with `t3 doctor --base-dir`, from a deliberately broken database. T3 itself was not opened on that copy, because it would have started the timers and running sessions a second time.

## A second copy on a drive

`backup.py --to /Volumes/NAME` copies the newest one in full to `T3 backup` on that drive and compares every file byte for byte. It refuses anything that is not an external drive, and says so when the drive is not encrypted.

## Files

`~/.local/state/t3-backup/`: `backup.log` (`OK`, `FAILED`, `TOLD`, `NOT-TOLD`), `failing` (there while copies fail), `errors.log`.

Check: `/usr/bin/python3 tests/test_t3_backup.py`.
