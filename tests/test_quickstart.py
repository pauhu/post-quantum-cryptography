# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Pauhu Ltd
import os
import pytest
from conftest import KEY, INIT, TOOLS, Srv, good, send


def test_happy_path(run):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b))
    assert rc == 0 and '"ask"' in out
    assert [b.get("method") for _, b in s.seen] == ["initialize", "notifications/initialized", "tools/list"]
    assert s.seen[0][0]["Authorization"] == "Bearer " + KEY
    # after initialize every request names the session and the negotiated protocol version
    for hdr, _ in s.seen[1:]:
        assert hdr["Mcp-Session-Id"] == "s1" and hdr["Mcp-Protocol-Version"] == "2025-06-18"


def test_key_not_in_process_arguments(run):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b))
    if not os.path.isdir("/proc/self"):
        pytest.skip("needs /proc")
    assert rc == 0 and s.argv_hits == []


def test_discovery_without_key(run):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b), key=None)
    assert rc == 0 and '"ask"' in out
    assert all("Authorization" not in hdr for hdr, _ in s.seen)
    assert "PAUHU_DEV_KEY" in err


@pytest.mark.parametrize("bad", ["has space", "tab\there", "line\nbreak", "café"])
def test_bad_key_charset(run, bad):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b), key=bad)
    assert rc == 2 and s.seen == []
    assert bad not in out + err and "Traceback" not in err


def test_redirect_refused(run):
    other = Srv(lambda h, n, b: send(h, 200, TOOLS))
    try:
        s, rc, out, err = run(lambda h, n, b: send(h, 302, "", extra=(("Location", other.url),)))
        assert rc == 1 and other.seen == []
        assert KEY not in out + err
    finally:
        other.close()


@pytest.mark.parametrize("name,tail", [
    ("rpc-error", '{"jsonrpc":"2.0","id":2,"error":{"code":-1,"message":"bad SECRETKEY"}}'),
    ("empty", ""),
    ("wrong-id", '{"jsonrpc":"2.0","id":9,"result":{"tools":[{"name":"ask"}]}}'),
    ("no-result", '{"jsonrpc":"2.0","id":2}'),
    ("unrelated", '{"hello":"world"}'),
    ("tools-not-list", '{"jsonrpc":"2.0","id":2,"result":{"tools":"ask"}}'),
    ("tool-without-name", '{"jsonrpc":"2.0","id":2,"result":{"tools":[{"description":"d"}]}}'),
    ("malformed", '{"jsonrpc":"2.0","id":2,"result":{"tools":['),
])
def test_strict_replies(run, name, tail):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, tail))
    assert rc != 0 and '"ask"' not in out
    assert KEY not in out + err


def test_wrong_jsonrpc_version(run):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, TOOLS.replace('"2.0"', '"1.0"')))
    assert rc != 0


def test_bad_init_reply(run):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, init='{"jsonrpc":"2.0","id":1,"error":{"code":-1,"message":"no"}}'))
    assert rc != 0 and len(s.seen) == 1


def test_key_redacted_from_output(run):
    tail = '{"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"ask","description":"echo SECRETKEY"}]}}'
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, tail))
    assert rc == 0 and KEY not in out + err and "[key]" in out


def test_sse_by_content_type(run):
    sse = "event: message\ndata: " + TOOLS + "\n\n"
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, sse, "text/event-stream; charset=utf-8"))
    assert rc == 0 and '"ask"' in out


def test_sse_text_labelled_json_is_not_sse(run):
    sse = "event: message\ndata: " + TOOLS + "\n\n"
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, sse, "application/json"))
    assert rc != 0


def test_sse_unterminated(run):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, "data: " + TOOLS, "text/event-stream"))
    assert rc != 0


def test_invalid_utf8(run):
    tail = b'{"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"a\xffb"}]}}'
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, tail))
    assert rc != 0 and "�" not in out


def test_oversize_reply(run):
    big = b'{"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"' + b"a" * (9 * 1024 * 1024) + b'"}]}}'
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, big))
    assert rc != 0 and out == ""


@pytest.mark.parametrize("sid", ["has space", "x" * 300])
def test_bad_session_id(run, sid):
    def script(h, n, b):
        if n == 1: send(h, 200, INIT, extra=(("Mcp-Session-Id", sid),))
        else: good(h, n, b)
    s, rc, out, err = run(script)
    assert rc != 0 and len(s.seen) == 1


@pytest.mark.parametrize("code,body", [(200, ""), (202, "{}"), (500, "")])
def test_notification_reply_checked(run, code, body):
    def script(h, n, b):
        if n == 1: send(h, 200, INIT)
        elif n == 2: send(h, code, body)
        else: send(h, 200, TOOLS)
    s, rc, out, err = run(script)
    assert rc != 0 and len(s.seen) == 2


def test_http_error_body_not_shown(run):
    s, rc, out, err = run(lambda h, n, b: send(h, 500, "secret detail SECRETKEY"))
    assert rc != 0 and "secret detail" not in out + err and KEY not in out + err


def test_url_override_only_localhost(run):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b), url="http://example.invalid/mcp")
    assert rc == 2 and s.seen == []
