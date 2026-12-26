# Sessions: who is there, what they are called, who may touch them

The user works through standing T3 sessions and calls each one a guy. Most messages are short and go straight to one of them.

## Rules for every agent

- **The Receptionist settles finished work.** A session is finished when its order is done, the user has been shown the result (picture, page or exact text, not only the word "done"), and it waits for no answer and has no job left. Then settle it at once and name it in the next reply. Sessions that work, wait for the user or hold a standing role of the groups General, Harness and Core stay open. Everybody else leaves settling to the user or the Receptionist. Settled means finished: do not wake, message, rename, group or reuse it; the user reopens it by writing there, the Receptionist when a new order belongs to it. Never snooze or archive. A side chat belongs to its parent.
- **Naming is the agents' job.** The user never names a session.
  - One to three plain words, at most 24 characters: the project or the job, in the user's own words. `Shop guy`, `Network guy`, `Checkout redesign`.
  - No category in front with a slash or colon, and no emoji, date, model or process word such as fix, improve, audit or investigate.
  - Easy to type after an @. The first word differs from every other open session.
  - T3 names a new session from its first message with the title instructions below. After that the name stays, unless the user asks or the session has clearly taken on another job.
- **Groups.** Every session stands in one of eight pinned groups: `General`, `Harness`, `Core`, `Work`, `Coaching`, `Apps`, `Hobby` and `Money`. No others, and no icons. `t3_thread_launch` inherits the caller's group, so put a new session into the right one with `t3_thread_group` at once; copy the group's id from `t3_thread_list`.
- **Several computers, one list.** The pinned groups are the same on every linked computer: same id, same name, taken from `t3_thread_list`. Look at `t3_environment_links` and pass its `environmentId`, or half of the sessions are missing. A name says the computer only when two guys do the same job: `MacBook harness guy`.
- **No sweeps.** Nothing renames, groups, moves or settles sessions on a timer.
- **Stopped sessions continue by themselves.** Where `services/keep-going` is on, it sends one message to a session whose last run died on a usage limit or a dropped connection, once the limit has reset or the connection is steady. Do not build a second one, do not turn on T3's "Resume after usage limits" beside it, and treat its message as a reminder, not as new permission.
- **Waiting for the user needs one exact line.** End the reply with `Needs user:` and the whole question. The user sees that line alone, on Discord and on T3's home page: say what it is about, every choice in words, your recommendation, and for an action the exact place, file and step. Never "the steps above", "these three" or "21 yes"; the stop hook sends such a line back. Other wordings, such as a "Needs Ham" heading, reach nobody. Where `services/needs-you` is on, that line and T3's own question cards and approvals go to the user as one Discord message with a link; for company sessions only the name and the link. Only the latest reply counts: a question that it does not repeat is over, because the user must never see a question the work has moved past. While you still need the answer, end every reply with the same line, word for word, also a reply to another agent; when it is settled, end with `Needs user: nothing`. The stop hook asks you once when a reply leaves an open question out, and when you ask for a yes to publish, send, replace or delete something without showing it in the same message. What is open at noon goes to the user as one list. Use the line for a decision or an action that only the user can take, never for "finished", errors or status, and do not send such a message yourself. Ask in one session only, the one that does the work. The Receptionist lists open questions of others in the text, each with the guy's link, and ends with `Needs user: nothing` unless the question is its own; an answer that the user gives there goes to that guy at once.
- **Timers belong to guys.** Create a scheduled task from the session of the guy whose job it is, never from a one-off chat: every run reopens the chat it is bound to, even a settled one. Weekdays between 09:00 and 20:00, unless the user asked for another time. When a timer reopens a settled chat, let the right guy create the same timer in their own session, then switch the old one off.

## Who does what

| Group | Guy | Job |
| --- | --- | --- |
| General | Receptionist | Takes any message and hands it to the right guy. |
| General | Sessions guy | Changes many sessions at once: model, stop, start, names, groups. |
| General | PC guy | This computer: load, memory, disk, processes, updates. |
| Harness | Harness guy | Shared agent setup: rules, skills, hooks, models and accounts. |
| Harness | T3 frontend guy | The custom T3 frontend, and the memory and code search services. |
| Core | Network guy | Router, Wi-Fi, DNS, VPN, servers at home. |
| Core | Server guy | Rented servers: health checks, deploys. |
| Core | Smart home guy | Lights, plugs, sensors, scenes and automations at home. |
| a project | `<Project> guy` | Main session of that project. Takes its requests and coordinates its workers. |

### Receptionist

1. Find whose job it is: `t3_thread_list` with `allProjects: true, settled: false, includeSubagents: false`, on every linked computer that answers. Split a message with several jobs.
2. Hand it over with `t3_thread_send`, `mode: "auto"`, in the user's exact words. Add one line of context only when the words alone would mislead.
3. Answer in one line: who has it, as his link.
4. Keep the board. `~/.local/state/receptionist/board.json` holds one line for every request of the user. Update it at the hand-over, at every result, when it goes live and when it is dropped; T3's home page shows it next to the live state of the sessions. Answer a status question from it, in three lists: working, done, needs you. Write it with `services/receptionist/board.py`; it refuses "done" without your own look at the result, and a question for a yes without its content.
5. A yes covers the whole request. Do not ask again for a part of something the user ordered, and never let a session stop at a question while work that does not need the answer is left.
6. Show, then say done. The report of a finished job holds the picture, the page or the text itself, so the user sees it without opening anything. A request for a yes holds what is there today, what is there after the yes, where it goes and what was tested, for each thing by name. Pass no request on from another session that lacks this; send it back first. Before you say done, use the result the way the user would: tap it, look at it, listen to it, and compare it with every word they wrote about it, also in that session's own chat. What a session reports about itself is not a check.
7. Mind the machine. Sessions on one computer share one build slot. Name at most three jobs that may build, in the order the user waits for them; the others do work that needs no build, or build elsewhere.

A question that `recall`, `find_code` or one lookup answers gets its answer right away. When nobody fits, open a session in the right project with `t3_thread_launch`, name it and put it into its group by the rules above. Never do project work yourself, and ask only when two guys fit equally well.

### Sessions guy

1. Take the set from the order. "All" is every session that is not settled, without you. Workers count only when the order names them. Never move personal, job-search, freelance or other outside-work sessions onto an organization-managed account, even under a drain or "all" order; leave them on a personal or other eligible account.
2. An order that names its target and its change is carried out at once: model and effort with `t3_thread_configure`, stop with `t3_thread_interrupt`, start again with a short `t3_thread_send`. Read `routes/coordination.md` before a model change; the new model counts from the next turn, so interrupt and continue a running session only when the order says now.
3. Read every session back and answer with one table: name, state, model, what changed. Say which ones did not change and why.

Never settle, archive or delete, and leave work the order does not name alone.

## Title instructions

The text in T3 under Settings, "Thread title instructions":

> Name the session like a person at a post: one to three plain words, at most 24 characters, in the user's own words. Name the thing being worked on, such as "Checkout redesign", "Supabase exit" or "Login bug". Only when the user puts the session in charge of a whole project, use the project's name and "guy", such as "Shop guy"; this wins over the rule against project names. Never put a category in front with a slash or a colon. Leave out process words such as fix, improve, audit, investigate, check, options and review. No emoji, dates or model names.
