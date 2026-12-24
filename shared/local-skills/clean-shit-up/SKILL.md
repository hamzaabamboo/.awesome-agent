---
name: clean-shit-up
description: Close out this session's own work. Saves what was learned, removes the temp files, processes and worktrees this session made, then hands over. Never touches other sessions, other projects or shared caches. Use it whenever the user says "clean up", "clean shit up", "free up space", "clear cache", "remove temp files", "document everything" or "hand over". Runs only when the user asks.
---

# Clean Shit Up

**Only your own mess.** Clean what this session made, in the project it worked on. Other projects, other sessions' files and worktrees, shared caches (npm, bun, uv, pip, TypeScript, Xcode, Docker) and app caches are out of scope: do not scan, prune, move or delete them, even when they look like junk or the disk is full. "Clean harder" means more of your own things, never someone else's.

Leave only the work and what the next person needs. **Save before you delete**: a temp folder often holds the only copy of a result.

## Pick the run

| When | Steps |
|---|---|
| The user asked for everything, or just named the skill | 1 to 6 |
| The user asked for space or temp files only | 1, 2 for your own temp files, 4, 6 |
| The user asked for documentation or a handover only | 1, 2, 5, 6 |

Work through the steps without asking again. Skip any step with nothing to do. Merging, deploying, paid services and messages to people still need their own request.

A subagent only stops its own processes and removes its own temp files. The parent runs the skill.

## 1. Take stock

`<skill>` is this skill's folder. Run these from the project, then list everything this task created: files, worktrees, branches, servers, browser sessions, background commands, schedules, Colab runtimes.

```bash
python3 -B <skill>/scripts/cleanup.py scan
git status -sb --ignored; git worktree list; git stash list
agent-browser session list
```

The scan lists only this session's temp folder and this project's worktrees. Worktrees that other sessions made stay in the list as information.

Also read the project's current-task record (`conductor/CURRENT_TASK.md` unless the project names another).

Done when every item is marked mine or not mine. Unknown counts as not mine.

## 2. Save what was learned

Go back over the whole session, including failed attempts and the user's corrections. Keep a lesson if the next agent would lose time without it and could not find it by looking at the code, config or `--help`.

| What it is | Where it goes |
|---|---|
| Rule or preference for this project | the project's `AGENTS.md` or `CLAUDE.md` |
| How something works, a trap, a fix that took effort | the matching topic file in the project's docs, linked from its index |
| Decision and its reason | the project's ADR folder, or the topic file if it has none |
| Rule or method for every project | the harness: the matching skill, route file or shared rules |
| How the user likes to work everywhere | agent memory |
| Where the work stands now | the current-task record |

- Correct the old statement in place, so each fact has one home and nothing contradicts it.
- Read through your own temp files. Move any result, screenshot or script that a doc, PR or person still needs into the project, and fix links that pointed at the temp copy.
- Write neutral facts. Leave out chat quotes, secrets and, in public repositories, private names.

Done when every lesson has a home and every temp file of yours is either saved or not needed.

## 3. Settle git

Commit your finished work and push it if this task has a go to push. Leave changes that are not yours exactly as they are, and name them in the handover.

Done when `git status` shows only changes you can name an owner for.

## 4. Clean

1. **Processes.** Stop the servers, browser sessions, background commands, schedules and Colab runtimes you started. Leave everyone else's running.
2. **Your own files.** `--mine` says this task made the path, `--looked` says you checked its contents in step 2. Most paths need both.

   ```bash
   python3 -B <skill>/scripts/cleanup.py clean --only named --mine PATH... --looked PATH... --yes
   ```

   A test repository you made for this task also needs `--throwaway-git PATH`, which discards its commits.
3. **Your own worktrees.** Remove one this session made when its work is merged or its branch is pushed, and no open thread or pull request still needs it. The branch stays.

   ```bash
   python3 -B <skill>/scripts/cleanup.py clean --only named --mine WORKTREE --looked WORKTREE --yes
   ```

The script refuses every path that is not marked `--mine`. Mark a path only when you can point to the command in this session that made it. `--whole-mac` lifts the limit. Use it only when the user asks in this request to clean the whole Mac; naming this skill is not that request.

The script checks each item again right before deleting it, and keeps anything in use, recently changed or uncommitted, and commits that exist nowhere else. When it refuses a path, fix the reason or leave the item. If it stops because it cannot tell which files are in use, the Mac is overloaded; nothing was lost, so run it again later. Delete by hand only a single file that this task created outside temp, such as a stray note in the project's parent folder.

### What stays

- Everything this session did not make, including stray files other sessions left in this project. Name them in the handover.
- Chat histories, app databases, Downloads, photos, audio, video, models, datasets, backups, finished builds and test evidence.
- Credentials, and logs or test output that belong to a project.
- `node_modules` and `.venv` in any project changed in the last 3 days or open in another thread. Removing them breaks that project until it reinstalls.
- Files inside another thread's project. Its own thread knows what they are for.
- Spotlight, system settings and anything that needs a password.

"Can be recreated" needs proof: name the command or source that brings it back and check it still works. Radio archives and other expiring downloads have been lost by assuming this.

## 5. Hand over

Do this after cleaning, so every path in it still exists.

- Update the current-task record: what is done and how it was checked, what is open, what is blocked and by whom, and the first next action.
- Run `handing-off-pro-max` for the full handover file, and link it from the record, when someone else is taking over, several things are still open, or the user asked for a handover. Otherwise the record is the handover.
- Commit these files, and push them if step 3 pushed. They were written after that commit.

Done when a new agent could start from the record alone, and every path and link in it opens.

## 6. Check and report

Run the scan, `git status -sb` and `agent-browser session list` again. Report in this shape, leaving out lines that do not apply:

```markdown
**Removed X GiB. Y GiB free now.**
- Removed: <groups with sizes>
- Kept: <largest items and why>
- Written down: <links to the docs changed>
- Handover: <link, and the first next action>
- Git: <branch, pushed or not, changes that are not mine>
```

X is the sum of the "Removed" lines the script prints. Y is what `df` says now. They will not add up, because other programs keep writing and macOS shares blocks between copied files. If space is still under 5 GiB, say so; freeing more is a separate request.
