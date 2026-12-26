#!/usr/bin/python3
"""Memory and code search for agents and for the T3 frontend.

server.py                   MCP over stdin and stdout, started by T3 for each agent
server.py --once            answers one web request on stdin and stdout; launchd starts it per connection
server.py --listen PORT     the same web answers from one process, for tests

The web part only reads: GET /recall?q=, GET /code?q= and GET /board, the Receptionist's list of what the user asked for. It listens on 127.0.0.1 and always needs the key in
~/.config/recall/token, because other programs on this Mac and containers can reach a local port.
"""
import hmac
import json
import os
import signal
import socketserver
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HOME = Path(os.environ.get("RECALL_HOME", Path.home()))
TOKEN = HOME / ".config/recall/token"
BOARD = HOME / ".local/state/receptionist/board.json"
PORT = 5746
APP = "t3code://app"
ORIGINS = {APP, *os.environ.get("RECALL_ORIGINS", "").split()}
VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]
MAX_QUERY = 300
REASONS = {200: "OK", 204: "No Content", 400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found",
           405: "Method Not Allowed", 500: "Internal Server Error"}
WORDS = {"type": "string", "description": "2 to 6 key words, not a sentence."}
COUNT = {"type": "integer", "minimum": 1, "maximum": 20}
TOOLS = [{
    "name": "recall",
    "description": "Search everything the user has said or decided before, in every agent and project, newest first. Use it "
                   "before acting on anything they may already have decided (names, wording, tools, models, workflow, how to "
                   "ship) and before asking them a question. Try a second wording if the first finds nothing. A newer message "
                   "beats an older one. If two wordings find nothing, say you found no earlier decision. Read a T3 thread it names for "
                   "the context.",
    "inputSchema": {"type": "object", "required": ["query"], "properties": {
        "query": WORDS, "project": {"type": "string", "description": "Folder name of the current project; its hits rank first."},
        "limit": COUNT}},
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
}, {
    "name": "find_code",
    "description": "Search the source code of all the user's projects at once. Use it to find how another project solved "
                   "something or where a name is defined. All words must be in the file; a word may be the start of a name. "
                   "Inside the current repository use grep instead.",
    "inputSchema": {"type": "object", "required": ["query"], "properties": {
        "query": WORDS, "project": {"type": "string", "description": "Search only this project."}, "limit": COUNT}},
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
}]


def look_up(kind, query, project, limit):
    # Loaded on the first search, so an idle helper stays at 6 MB.
    if kind == "recall":
        import past
        return past.recall(query, project, limit), lambda result: past.as_text(result, 700)
    import find_code
    return find_code.find_code(query, project, limit), find_code.as_text


def checked(query, project, limit):
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be text")
    if not isinstance(project or "", str):
        raise ValueError("project must be text")
    try:
        count = max(1, min(int(limit or 6), 20))
    except (TypeError, ValueError):
        raise ValueError("limit must be a number") from None
    return query.strip()[:MAX_QUERY], (project or "").strip()[:120], count


def call_tool(params):
    name, arguments = params.get("name"), params.get("arguments") or {}
    if name not in ("recall", "find_code") or not isinstance(arguments, dict):
        raise ValueError("unknown tool")
    asked = checked(arguments.get("query"), arguments.get("project"), arguments.get("limit"))
    try:
        result, as_text = look_up(name, *asked)
        return {"content": [{"type": "text", "text": as_text(result)}], "isError": False}
    except Exception as error:
        return {"content": [{"type": "text", "text": f"The search failed: {type(error).__name__}"}], "isError": True}


def rpc(message):
    """The JSON-RPC reply, or None for a notification."""
    if not isinstance(message, dict) or not isinstance(message.get("method"), str):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
    if "id" not in message:
        return None
    method, params = message["method"], message.get("params")
    params = params if isinstance(params, dict) else {}
    reply = {"jsonrpc": "2.0", "id": message["id"]}
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {**reply, "result": {"protocolVersion": asked if asked in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}},
                                    "serverInfo": {"name": "recall", "version": "1.0.0"}}}
    if method == "ping":
        return {**reply, "result": {}}
    if method == "tools/list":
        return {**reply, "result": {"tools": TOOLS}}
    if method == "tools/call":
        try:
            return {**reply, "result": call_tool(params)}
        except ValueError as error:
            return {**reply, "error": {"code": -32602, "message": str(error)}}
    return {**reply, "error": {"code": -32601, "message": "Method not found"}}


def serve_agent():
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        try:
            reply = rpc(json.loads(line))
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if reply is not None:
            sys.stdout.buffer.write(json.dumps(reply, ensure_ascii=False).encode() + b"\n")
            sys.stdout.buffer.flush()


def has_key(headers):
    try:
        key = TOKEN.read_text().strip()
    except OSError:
        return False
    return bool(key) and hmac.compare_digest(headers.get("authorization", "").encode(), f"Bearer {key}".encode())


def board():
    """The list as the page expects it: a field without a value is left out."""
    value = json.loads(BOARD.read_text())
    return {**value, "items": [{name: part for name, part in item.items() if part is not None} for item in value["items"]]}


def answer(method, target, headers):
    """(status, JSON value or None) for one web request."""
    if headers.get("host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}") or headers.get("origin", APP) not in ORIGINS:
        return 403, None
    if method == "OPTIONS":
        return 204, None
    if not has_key(headers):
        return 401, None
    url = urlsplit(target)
    if url.path == "/board" and method == "GET":
        return (200, board()) if BOARD.exists() else (404, None)
    kind = {"/recall": "recall", "/code": "find_code"}.get(url.path)
    if kind is None:
        return 404, None
    if method != "GET":
        return 405, None
    given = {name: values[0] for name, values in parse_qs(url.query).items()}
    try:
        return 200, look_up(kind, *checked(given.get("q"), given.get("project"), given.get("limit")))[0]
    except ValueError as error:
        return 400, {"error": str(error)}


def serve_web(source, sink):
    """Answers one request and closes. Never writes a query anywhere."""
    status, value, headers = 400, None, {}
    try:
        parts = source.readline(8192).decode("latin-1").split()
        for _ in range(100):
            line = source.readline(8192).decode("latin-1").strip()
            if not line:
                break
            name, _, content = line.partition(":")
            headers[name.strip().lower()] = content.strip()
        if len(parts) == 3:
            status, value = answer(parts[0], parts[1], headers)
    except Exception as error:
        status, value = 500, {"error": type(error).__name__}
    body = b"" if value is None else json.dumps(value, ensure_ascii=False).encode()
    lines = [f"HTTP/1.1 {status} {REASONS[status]}", "Connection: close", "Cache-Control: no-store", f"Content-Length: {len(body)}"]
    if body:
        lines.append("Content-Type: application/json; charset=utf-8")
    # The packaged T3 app takes its Origin off every request, and still refuses a reply that does not name it.
    origin = headers.get("origin", APP)
    if origin in ORIGINS:
        lines += [f"Access-Control-Allow-Origin: {origin}", "Vary: Origin", "Access-Control-Allow-Methods: GET",
                  "Access-Control-Allow-Headers: authorization", "Access-Control-Allow-Private-Network: true",
                  "Access-Control-Max-Age: 600"]
    try:
        sink.write(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body)
        sink.flush()
    except OSError:
        pass


class Handler(socketserver.StreamRequestHandler):
    timeout = 10

    def handle(self):
        serve_web(self.rfile, self.wfile)


class Listener(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main():
    global PORT
    if sys.argv[1:2] == ["--listen"]:
        PORT = int(sys.argv[2])
        with Listener(("127.0.0.1", PORT), Handler) as listener:
            listener.serve_forever()
    elif sys.argv[1:] == ["--once"]:
        # launchd connects stderr to the client as well, and a client that never finishes must not keep this alive.
        os.dup2(os.open(os.devnull, os.O_WRONLY), 2)
        signal.alarm(20)
        serve_web(sys.stdin.buffer, sys.stdout.buffer)
    else:
        serve_agent()


if __name__ == "__main__":
    main()
