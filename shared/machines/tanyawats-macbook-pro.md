# Machine Overrides: Tanyawats-MacBook-Pro

Loaded for `Tanyawats-MacBook-Pro.local` only (do not apply to `A298`).

## Model Routing
- **Default route:** Follow `agent-usage` (`--route-only --json`) and the prompt route notice for model/account selection: `claude-opus-5-6` / `gpt-6.1-sol` / `gemini-4-neon` at `medium` for main work, design included (`claude-sonnet-5-6` / `gpt-6.1-terra` / `gemini-4-hydrogen` for side threads), raised to `high` when quota is behind pace. On Claude nothing stands above Opus. `gpt-6.3-astra` and `gemini-4-carbon` run only when the user names them for that job; never pick them yourself. Set model/effort explicitly; never restart a running worker just to switch models. Check `agent-usage` before starting threads/delegates/fan-out/Colab and report usage + route when spent.

## macOS Automation
- **macOS automation (permission-gated):** `osascript`, AppleScript, Automator, Finder/Terminal control, and `open` / `open -R` / `open -a` are forbidden by default and permitted only when explicitly requested in the current turn (exception: `open -a <app>` for needed developer tooling). When authorized for a file/app, run it (`open -R <file>`, `open -a <app> <file>`, `code <path>`); for an authorized URL, route to the matching personal/work Chrome profile read from browser metadata.

## Colab GPU
- **Colab GPU:** Use `colab-gpu` without asking for heavy GPU jobs slow/unsupported on this Mac. T4 default (L4/A100 only after T4 is measured insufficient). One job-named runtime per task; stop right after verified download; snapshot ledger start/stop; report CU + hours. Ask only under 50 CU; never buy CU.

## Chrome Pin & Local Scripts (MacBook Pro Only)
- **Chrome safety:** Never update, reinstall, or relaunch the user's Chrome (`com.google.Keystone` auto-update pinned off: `UpdateDefault=0`, `checkInterval=0`). Run `meta/disk-guard.sh` before heavy work (removes Chrome `OptGuideOnDeviceModel` first) and `meta/chrome-profile-backup.sh` before Chrome/profile/disk changes.
- **Gemini web & standalone sites:** Use `bash ~/.awesome-agent/meta/gemini-ask.sh "<prompt>"` (dedicated `~/.agent-chrome` on port 9333 via `meta/agent-chrome.sh`); never wait on the real-Chrome Allow prompt for tasks that only need a reachable site.
