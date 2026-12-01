# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Pauhu Ltd
"""Pauhu connection quickstart (Python 3.9+, standard library only).

Lists the tools the Pauhu demo backend offers. Listing works without a key.
Answers need a free Pauhu developer key in PAUHU_DEV_KEY; if it is set it is sent as a bearer header."""
import http.client, json, math, os, re, sys, threading, urllib.error, urllib.request

ENDPOINT = "https://api.pauhu.ai/mcp"
PROTOCOL = "2025-06-18"
MAX_REPLY = 8 * 1024 * 1024  # bytes
DEADLINE = 120  # seconds for one whole request
KEY_RE = re.compile(r"pdev_[A-Za-z0-9_-]{32,256}")  # prefix and alphabet as the backend accepts them; the 32 minimum is this client's own
LEAK = "reply contained your key; not shown"
SUPPORTED = ("2025-06-18", "2025-03-26", "2024-11-05")
SID_RE = re.compile(r"[\x21-\x7e]{1,256}")
KEY_HELP = ("Answers need a free Pauhu developer key: sign in with GitHub at https://api.pauhu.dev/v1/dev/github/start "
            "(terms: https://pauhu.dev/developer-terms/). Set it in your own shell as PAUHU_DEV_KEY.")


class McpError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        raise McpError("the server tried to redirect; refused so the key goes to one place only")


_open = urllib.request.build_opener(_NoRedirect).open


def _read(r, cap):
    buf = b""
    try:
        while len(buf) <= cap:
            chunk = r.read(min(65536, cap + 1 - len(buf)))
            if not chunk:
                break
            buf += chunk
    except (OSError, http.client.HTTPException) as e:
        raise McpError("the server reply broke off (%s)" % type(e).__name__)
    if len(buf) > cap:
        raise McpError("the server reply is too large")
    if (getattr(r, "length", None) or 0) > 0:
        raise McpError("the server reply broke off (incomplete)")
    return buf


def _exchange(url, body, key, sid, proto):
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if key:
        h["Authorization"] = "Bearer " + key
    if sid:
        h["Mcp-Session-Id"] = sid
    if proto:
        h["MCP-Protocol-Version"] = proto
    data = json.dumps(body, allow_nan=False).encode()
    try:
        r = _open(urllib.request.Request(url, data, h), timeout=60)
    except ValueError:
        raise McpError("the request could not be built")  # raw text may hold the key
    except urllib.error.HTTPError as e:
        raise McpError("HTTP %d" % e.code)  # the error body is untrusted and not shown
    except http.client.HTTPException as e:
        raise McpError("the server connection broke off (%s)" % type(e).__name__)
    except (urllib.error.URLError, OSError) as e:
        raise McpError("cannot reach the server (%s)" % type(e).__name__)
    with r:
        raw = _read(r, MAX_REPLY)
        if "id" not in body and (r.status != 202 or raw):
            raise McpError("the server did not answer the notification with an empty 202")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise McpError("the server reply is not UTF-8")
        return r.headers.get("Mcp-Session-Id"), (r.headers.get("Content-Type") or ""), text


def post(url, body, key, sid=None, proto=None):
    """One JSON-RPC POST under one whole-request deadline. Returns (session id, content type, text)."""
    box = {}
    def work():
        try:
            box["ok"] = _exchange(url, body, key, sid, proto)
        except BaseException as e:
            box["err"] = e
    t = threading.Thread(target=work, daemon=True)
    t.start(); t.join(DEADLINE)
    if t.is_alive():
        raise McpError("the server reply took too long")
    if "err" in box:
        raise box["err"]
    return box["ok"]


def _bad_const(c):
    raise ValueError(c)


def _float(x):
    v = float(x)
    if not math.isfinite(v):
        raise ValueError(x)
    return v


def _members(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("duplicate member")
    return d


def check(x):
    """Validate decoded strings and object keys (a lone surrogate raises ValueError); returns x unchanged."""
    if isinstance(x, str):
        x.encode("utf-8")
    elif isinstance(x, list):
        for v in x:
            check(v)
    elif isinstance(x, dict):
        for k, v in x.items():
            check(k)
            check(v)
    return x


def emit(text, key, err=False):
    """Print text, or only the fixed leak notice if it holds the key. Nothing is rewritten. True if printed."""
    if key and key in text:
        print(LEAK, file=sys.stderr)
        return False
    print(text, file=sys.stderr if err else sys.stdout)
    return True


def parse(text, ctype, want_id, key=""):
    """The one JSON-RPC reply with id want_id, validated as sent. The body is read as server-sent events
    only when the Content-Type says so. Raises McpError on an error reply or a malformed one."""
    try:
        if ctype.split(";")[0].strip().lower() == "text/event-stream":
            t = text.replace("\r\n", "\n").replace("\r", "\n")
            if not t.endswith("\n\n"):
                raise McpError("incomplete event stream")
            msgs = ["\n".join(l[6:] if l[5:6] == " " else l[5:] for l in ev.split("\n") if l.startswith("data:"))
                    for ev in t.split("\n\n")]
        else:
            msgs = [text]
        found = []
        for m in filter(None, (x.strip() for x in msgs)):
            msg = json.loads(m, parse_constant=_bad_const, parse_float=_float, object_pairs_hook=_members)
            for x in msg if isinstance(msg, list) else [msg]:
                if not isinstance(x, dict) or x.get("jsonrpc") != "2.0":
                    raise McpError("the server sent a message that is not JSON-RPC 2.0")
                if "method" not in x and type(x.get("id")) is int and x["id"] == want_id:
                    found.append(check(x))
    except (ValueError, RecursionError):
        raise McpError("unreadable reply")
    if len(found) != 1:
        raise McpError("the server sent no single reply for this request")
    f = found[0]
    if ("error" in f) == ("result" in f):
        raise McpError("the server reply must hold exactly one of result and error")
    if "error" in f:
        c = f["error"].get("code") if isinstance(f["error"], dict) else None
        # server error text is never shown: only the numeric JSON-RPC code
        raise McpError("server returned an error" + (" (code %d)" % c if type(c) is int and abs(c) < 10**9 else ""))
    if not isinstance(f["result"], dict):
        raise McpError("the server result is not an object")
    return f["result"]


def tools_ok(result):
    t = result.get("tools")
    if not isinstance(t, list) or not all(isinstance(x, dict) and isinstance(x.get("name"), str) and x["name"] for x in t):
        raise McpError("the tool list has an unexpected shape")
    return t


def run(url, key):
    sid, ctype, text = post(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": {"name": "pauhu-quickstart", "version": "0.1.0"}}}, key)
    init = parse(text, ctype, 1, key)
    proto = init.get("protocolVersion")
    if proto not in SUPPORTED:
        raise McpError("the server negotiated a protocol version this client does not support")
    if sid is not None and not SID_RE.fullmatch(sid):
        raise McpError("the server sent an unusable session id")
    post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, key, sid, proto)
    _, ctype, text = post(url, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, key, sid, proto)
    return tools_ok(parse(text, ctype, 2, key))


def parse_mode(argv):
    """quickstart.sh uses this: read one reply from stdin, print the init protocol version or the tool list."""
    key = os.environ.get("PAUHU_DEV_KEY", "")
    want = int(argv[0])
    kinds = {"json": "application/json", "sse": "text/event-stream"}
    if argv[1] not in kinds:
        print("error: unknown reply kind", file=sys.stderr)
        return 1
    try:
        try:
            text = sys.stdin.buffer.read().decode("utf-8")
        except UnicodeDecodeError:
            raise McpError("the server reply is not UTF-8")
        result = parse(text, kinds[argv[1]], want, key)
        if want == 1:
            if result.get("protocolVersion") not in SUPPORTED:
                raise McpError("the server negotiated a protocol version this client does not support")
            return 0 if emit(result["protocolVersion"], key) else 1
        else:
            return 0 if emit(json.dumps(tools_ok(result), indent=2, ensure_ascii=False), key) else 1
    except McpError as e:
        emit("error: %s" % e, key, True)
        return 1
    return 0


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--parse":
        return parse_mode(sys.argv[2:])
    key = os.environ.get("PAUHU_DEV_KEY", "")
    if key and not KEY_RE.fullmatch(key):
        print("error: PAUHU_DEV_KEY is not a Pauhu developer key (pdev_ then 32 or more letters, digits, - or _). " + KEY_HELP, file=sys.stderr)
        return 2
    url = os.environ.get("PAUHU_MCP_URL") or ENDPOINT
    if url != ENDPOINT and not re.match(r"http://localhost:\d+/", url):
        print("error: PAUHU_MCP_URL may only point at http://localhost:<port>/ (for tests)", file=sys.stderr)
        return 2
    if not key:
        print("note: no PAUHU_DEV_KEY set; listing tools only. " + KEY_HELP, file=sys.stderr)
    try:
        tools = run(url, key)
    except McpError as e:
        emit("error: %s" % e, key, True)
        return 1
    return 0 if emit(json.dumps(tools, indent=2, ensure_ascii=False), key) else 1


if __name__ == "__main__":
    sys.exit(main())
