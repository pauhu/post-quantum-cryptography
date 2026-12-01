# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Pauhu Ltd
"""Local fake MCP server and a runner for the three quickstart examples. No live endpoint, no real key."""
import glob, json, os, shutil, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLES = os.environ.get("QS_EXAMPLES") or os.path.join(HERE, "..", "examples")
KEY = "pdev_SECRETKEY_abcdefghijklmnopqrstuvwxyz0123"
LEAK = "reply contained your key; not shown"
INIT = '{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-06-18","capabilities":{}}}'
TOOLS = '{"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"ask","description":"d"}]}}'

RUNNERS = {
    "py": ([sys.executable, "-I", "quickstart.py"], "bash"),
    "mjs": ([shutil.which("node") or "node", "quickstart.mjs"], "node"),
    "sh": ([shutil.which("bash") or "bash", "quickstart.sh"], "curl"),
}


class Srv:
    """script(handler, n, body) writes the reply for the n-th request."""
    def __init__(self, script):
        outer = self
        outer.seen = []
        outer.argv_hits = []
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.seen.append(({k.title(): v for k, v in self.headers.items()}, body))
                for f in glob.glob("/proc/[0-9]*/cmdline"):  # does any process hold the key in its arguments?
                    try:
                        if KEY.encode() in open(f, "rb").read() and b"pytest" not in open(f, "rb").read():
                            outer.argv_hits.append(f)
                    except OSError:
                        pass
                try:
                    script(self, len(outer.seen), body)
                except (BrokenPipeError, ConnectionResetError):
                    pass
        self.httpd = HTTPServer(("localhost", 0), H)
        self.url = "http://localhost:%d/mcp" % self.httpd.server_port
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
    def close(self):
        self.httpd.shutdown(); self.httpd.server_close()


def send(h, code, data, ctype="application/json", extra=(("Mcp-Session-Id", "s1"),), ctype_name="Content-Type"):
    if isinstance(data, str):
        data = data.encode()
    h.send_response(code)
    h.send_header(ctype_name, ctype); h.send_header("Content-Length", str(len(data)))
    for k, v in extra:
        h.send_header(k, v)
    h.end_headers(); h.wfile.write(data)


def good(h, n, body, tail=TOOLS, ctype="application/json", init=INIT, init_ctype="application/json"):
    if n == 1:
        send(h, 200, init, init_ctype)
    elif n == 2:
        send(h, 202, "")
    else:
        send(h, 200, tail, ctype)


@pytest.fixture(params=sorted(RUNNERS))
def run(request, tmp_path):
    cmd, tool = RUNNERS[request.param]
    if not shutil.which(tool) or not shutil.which(cmd[0]) or (request.param == "sh" and not shutil.which("curl")):
        pytest.skip(tool + " not installed")
    made = []
    def go(script, key=KEY, extra_env=None, url=None):
        s = Srv(script); made.append(s)
        rec = tmp_path / "rec"; rec.mkdir(exist_ok=True)
        log = tmp_path / "argv.log"; log.write_text("")
        for t in ("python3", "curl"):  # recorders: every argument given to a child process lands in the log
            real = shutil.which(t)
            if real:
                w = rec / t
                w.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >> "' + str(log) + '"\nexec "' + real + '" "$@"\n')
                w.chmod(0o755)
        s.argv_log = log
        env = {"PATH": str(rec) + os.pathsep + os.environ["PATH"], "HOME": str(tmp_path), "PAUHU_MCP_URL": url or s.url}
        if key is not None:
            env["PAUHU_DEV_KEY"] = key
        env.update(extra_env or {})
        p = subprocess.run(cmd, cwd=EXAMPLES, env=env, capture_output=True, timeout=150)
        return s, p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
    go.kind = request.param
    yield go
    for s in made:
        s.close()
