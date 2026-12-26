"""Adds processes up into jobs and decides which jobs may be ended."""
import os
import re
from dataclasses import dataclass, field

HOME = os.path.expanduser("~")
SHELLS = {"sh", "bash", "zsh", "fish", "dash", "ksh"}
TOOLS = {"node", "bun", "bunx", "deno", "npm", "pnpm", "yarn", "uv", "ffmpeg", "ffprobe", "esbuild", "tsc", "tsgo", "jest", "vitest", "java",
         "gradle", "git", "rg", "jq", "magick", "cargo", "rustc", "go", "clang", "swiftc", "swift-frontend", "xcodebuild", "ruby", "php", "blender"}
DATABASES = {"postgres", "mysqld", "mariadbd", "redis-server", "mongod"}
AGENTS = {"claude", "codex", "agy", "hermes", "opencode", "gemini"}
SESSION_HOLDERS = {"tmux", "screen", "sshd", "login"}
BROWSERS = ("Google Chrome for Testing", "chrome-headless-shell", "headless_shell", "ms-playwright", "agent-browser", ".cache/puppeteer")
APP_FOLDERS = ("/Applications/", HOME + "/Applications/")
AGENT_RUNTIMES = ("/Applications/ChatGPT.app/Contents/Resources/cua_node/", "/Applications/Xcode")
TERMINALS = ("T3 Code", "Terminal", "iTerm", "Ghostty", "Visual Studio Code", "Warp", "kitty")
WINDOWLESS = {"blender": {"-b", "--background"}, "gimp": {"-i", "--no-interface"}}
SYSTEM_FOLDERS = ("/System/", "/usr/libexec/", "/usr/sbin/", "/sbin/")
VIDEO_DECODER = "VTDecoderXPCService"
OWN_SERVICES = "/.awesome-agent/services/"
CAREFUL = {"install", "add", "ci", "publish", "deploy", "push", "pull", "clone", "fetch", "upload", "migrate", "restore", "dump", "rsync", "scp", "brew",
           "login", "pg_dump", "pg_restore", "colab"}
CAREFUL_WEIGHT = 1 / 3
SCRIPT = re.compile(r"\w[\w.-]{0,60}\.(?:[cm]?[jt]sx?|py|sh|rb)")


@dataclass
class Job:
    key: object
    members: list = field(default_factory=list)
    weight: float = 1.0

    @property
    def size(self):
        return sum(process.size for process in self.members)

    @property
    def rank(self):
        return self.size * self.weight

    @property
    def biggest(self):
        return max(self.members, key=lambda process: process.size)

    @property
    def marks(self):
        merged = {}
        for process in sorted(self.members, key=lambda process: process.size):
            merged.update(process.marks)
        return merged

    @property
    def label(self):
        browser, main = self.marks.get("browser"), self.biggest
        if is_browser(main):
            return f"test browser {browser}" if browser else "test browser"
        names = map(os.path.basename, (main.args or ())[1:])
        script = next((name for name in names if SCRIPT.fullmatch(name)), "")
        return f"{base(main)} {script}".strip()


def base(process):
    return os.path.basename(process.path) or process.name


def is_browser(process):
    return any(mark in (process.path or process.name) for mark in BROWSERS)


def is_tool(process):
    name = base(process).lower()
    return name in TOOLS or name.startswith("python") or is_browser(process)


def is_agent(process):
    if {base(process), process.name} & AGENTS or base(process).startswith("codex") or "/claude/versions/" in process.path:
        return True
    script = (process.args or ("", ""))[1:2]
    return bool(script) and ("/claude-code/" in script[0] or os.path.basename(script[0]) in AGENTS)


def is_windowless(process):
    given = {part.split("=")[0] for part in process.args or ()}
    own = next((flags for app, flags in WINDOWLESS.items() if base(process).lower().startswith(app)), set())
    return bool(given & ({"--headless"} | own))


def is_app(process):
    if process.path.startswith(AGENT_RUNTIMES) or is_browser(process) or is_windowless(process):
        return False
    return process.path.startswith(APP_FOLDERS) or (not process.path and process.name.startswith(TERMINALS))


def is_typed_in(process):
    """A shell someone types into, as opposed to one that runs a single command."""
    if process.name.lstrip("-") not in SHELLS or process.args is None:
        return False
    return not any(part == "-c" or (part.startswith("-") and not part.startswith("--") and part.endswith("c")) or not part.startswith("-")
                   for part in process.args[1:])


def is_edge(process):
    return (is_agent(process) or is_app(process) or is_typed_in(process) or process.name in SESSION_HOLDERS
            or process.path.startswith(SYSTEM_FOLDERS))


def is_kept(process):
    return is_edge(process) or base(process) in DATABASES or process.pid == os.getpid() or any(OWN_SERVICES in part for part in (process.args or ()))


def is_careful(process):
    return base(process) in CAREFUL or any(os.path.basename(part) in CAREFUL for part in (process.args or ())[:4])


def find_jobs(processes, trust_orphans=False):
    """Every job that may be ended. trust_orphans is for crash reports, which don't say who started a process."""
    jobs = {}
    for process in processes.values():
        if process.name == VIDEO_DECODER:
            jobs.setdefault(VIDEO_DECODER, Job(VIDEO_DECODER)).members.append(process)
            continue
        if is_kept(process):
            continue
        root, seen = process, {process.pid}
        while root.parent in processes and root.parent not in seen and not is_edge(processes[root.parent]):
            root = processes[root.parent]
            seen.add(root.pid)
        above = processes.get(root.parent)
        if above is None:
            by_agent = bool(process.marks) or (trust_orphans and is_tool(process))
            if not (by_agent or is_browser(process)):
                continue
            key = ("group", process.group) if process.marks and process.group and not is_browser(root) else root.pid
        elif is_agent(above):
            key = root.pid
        elif is_typed_in(above) or above.name in SESSION_HOLDERS or any(name in (above.path or above.name) for name in TERMINALS):
            if not is_tool(process):
                continue
            key = ("by hand", root.pid)
        else:
            continue
        jobs.setdefault(key, Job(key)).members.append(process)
    for job in jobs.values():
        if (isinstance(job.key, tuple) and job.key[0] == "by hand") or any(is_careful(process) for process in job.members):
            job.weight = CAREFUL_WEIGHT
    return sorted(jobs.values(), key=lambda job: -job.rank)
