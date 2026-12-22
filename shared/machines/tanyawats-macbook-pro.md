# Machine Overrides: Tanyawats-MacBook-Pro

Loaded for `Tanyawats-MacBook-Pro.local` only (do not apply to `A298`).

## Model Routing
- **Default route:** Antigravity `gemini-helium` at `medium` (`thought_level: medium`) for main threads, side threads, delegates, and subagents. Fall back to Claude (`claude-opus-5-6` / `claude-sonnet-5-6` medium; use `fable-5-2` for large unattended multi-agent orchestration) or Codex (`gpt-6.1-sol` / `gpt-6-luna` medium) only when Antigravity/Helium is unavailable or quota-blocked. Effort levels do not map across model versions — retest `low` for fast interactive tasks and `medium` as default. Set model/effort explicitly; never restart a running worker just to switch models. Check `agent-usage` before starting threads/delegates/fan-out/Colab and report usage + route when spent.

## macOS Automation
- **macOS automation (permission-gated):** `osascript`, AppleScript, Automator, Finder/Terminal control, and `open` / `open -R` / `open -a` are forbidden by default and permitted only when explicitly requested in the current turn (exception: `open -a <app>` for needed developer tooling). When authorized for a file/app, run it (`open -R <file>`, `open -a <app> <file>`, `code <path>`); for an authorized URL, route to the matching personal/work Chrome profile read from browser metadata.

## Colab GPU
- **Colab GPU:** Use `colab-gpu` without asking for heavy GPU jobs slow/unsupported on this Mac. T4 default (L4/A100 only after T4 is measured insufficient). One job-named runtime per task; stop right after verified download; snapshot ledger start/stop; report CU + hours. Ask only under 50 CU; never buy CU.

## Chrome Pin & Local Scripts (MacBook Pro Only)
- **Chrome safety:** Never update, reinstall, or relaunch the user's Chrome (`com.google.Keystone` auto-update pinned off: `UpdateDefault=0`, `checkInterval=0`). Run `meta/disk-guard.sh` before heavy work (removes Chrome `OptGuideOnDeviceModel` first) and `meta/chrome-profile-backup.sh` before Chrome/profile/disk changes.
- **Gemini web & standalone sites:** Use `bash ~/.awesome-agent/meta/gemini-ask.sh "<prompt>"` (dedicated `~/.agent-chrome` on port 9333 via `meta/agent-chrome.sh`); never wait on the real-Chrome Allow prompt for tasks that only need a reachable site.
