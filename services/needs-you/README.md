# Needs you

Sends the user one message when a T3 session on this Mac waits for a decision, marks it when it is answered, and lists at noon what is still open. A plain Python script, started by launchd every two minutes; no agent and no model.

`install.sh` turns it on for one Mac, `install.sh --remove` turns it off. `needs_you.py --dry-run` prints every open question with its state and what a pass would do now; it sends and stores nothing.

## What counts as a question

- A question card or an approval that T3 shows in the chat and that is still open.
- The newest answer of a session, when it has a line that starts with `Needs user:` or `External blocker:`, also in bold or in a list. When that line ends with a colon, the list or code after it belongs to the question.

The question must make sense on its own, because the user sees nothing else. `shared/hooks/question_line.py` reads the line for this service and for the stop hooks of Claude Code, Codex and Antigravity; those send an agent back once when a reply drops its open question, or when its question points to another message ("the steps above"), answers in codes ("21 yes") or belongs to another session. A question that asks for a yes to publish, push, ship, merge, deploy, send, install, replace or delete something is sent back as well when its message does not show the thing itself: an embedded picture or video, the exact text in a quote or code block, or what is there today and after the yes. Links and paths do not count, and the same question repeated word for word needs it only once. T3's home page reads the line by the same rules (`asks/marked.ts` in the custom frontend).

Only in sessions that the user has not settled, archived or snoozed. Workers and side chats never count, and neither do finished work, errors and status.

## When it is sent

- Two minutes after the question, once, and not at all when the user has read it in T3 or opened the chat since.
- The same words again, without an answer in between, are the same question. After an answer they are a new one.
- Also while the session works on something else, for example because another agent wrote to it.
- When the other computer cannot be reached, the question waits and is sent once later, unless it was answered or read by then.

## When it is closed

- The user writes in the chat, answers the card, or settles or archives the session. Snoozing changes nothing.
- The session has moved on: its next finished answer does not repeat the question. The same words keep it open without a second ping, other words replace it.

A run that is still going, an answer that says nothing, such as "—", and `/compact` close nothing. An agent does not lose a question by accident: the stop hook sends a reply back once when it drops an open question without a word. T3's home page also hides a question while the session works on something newer. A question that comes back in the same words is opened again in the same message.

## Once a day

In the first pass after 12:00, at the latest at 14:59:

- One message to the user with every open question, oldest first, also those they have read; none when nothing is open. Both Macs share that one message.
- One message to the Receptionist, or to the harness session on a Mac without one, with the sessions where a message has waited more than 45 minutes behind a running turn. The user does not get that.

**Company sessions:** for the managed account in `~/.config/agent-usage/accounts.json`, and for projects under the folders in `private_folders`, only the name of the session and the link leave this Mac. When this cannot be read, the session counts as private. The stored state never holds the text of a question.

## The lists on the phone

T3's phone app cannot show the custom home page, so the same lists stand in one Discord message (`phone.py`): working now, done today and yesterday, only the user can do, open questions, and what nobody works on. It is edited in place in the pass after something changed, and never pings. `needs_you.py --phone` prints it without sending.

- What was asked for comes from the Receptionist's list (`~/.local/state/receptionist/board.json`); a Mac without that file sends nothing. Who works now comes from the sessions on this Mac; for sessions elsewhere the list is believed.
- At most eight lines a list, shorter until all of it fits into one message. Of a company session only the name. File paths shrink to the file's name, and only `https` links to public hosts stay.
- The pictures of the newest four finished requests, as small JPEGs, never of a company session or of a session named in `no_pictures_from`.
- Finished work without `checked` says "not checked yet"; a list older than two hours while sessions run says so.

## When the pings themselves stop

When the sending command does not get through for ten minutes, the Receptionist hears it once, with the time since when, and once more when it works again, with the number of questions that waited. Without a Receptionist it goes to the harness session. A single failure, a message that was refused, a Mac that just woke up and a Mac without internet raise no alarm.

A pass that has something to send learns it from that call. Any other pass opens one plain connection to `reach` and closes it again; it does not log in.

## Setup

`shared/needs-you.local.json` (not in git):

```json
{"command": ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "other-mac", "python3 path/to/send_command.py"], "reach": "other-mac:22", "private_folders": ["~/work"], "phone": true, "no_pictures_from": ["Photo guy"]}
```

`phone` turns the message with the lists on.

`reach` is the computer that sends; leave it out when the command runs on this Mac.

The command gets one more argument and JSON on its input: `send` with `{key, who, question, options, link, private}`, `done` with `{key}` and perhaps `text`, `reopen` with `{key}`, and `digest` with `{day, from, items}`, where `from` is the T3 environment and each item also has `since`. `board` gets `{embeds, files}` for the lists on the phone, with each file as base64: the command keeps one message, posts it silently the first time and edits it from then on. Exit code 0 means that it took the message, and 2 together with a line of JSON with `"ok": false` that it never will. After anything else, also a 2 without that line, the next pass tries again. It must know a `key` again, because a call whose answer got lost is repeated.

## Files

`~/.local/state/needs-you/`: `state.json` (which question was sent, by key), `log.jsonl` (every message, without its text), `errors.log`.

Checks: `python3 tests/test_needs_you.py` and `python3 tests/test_phone.py`, on made-up data.
