# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Pauhu Ltd
import json
import os
import pytest
from conftest import KEY, LEAK, INIT, TOOLS, Srv, good, send


def test_happy_path(run):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b))
    assert rc == 0 and json.loads(out)[0]["name"] == "ask"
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
    assert bad.replace("\\", "") not in out + err or len(bad) < 3


def test_redirect_refused(run):
    other = Srv(lambda h, n, b: send(h, 200, TOOLS))
    try:
        s, rc, out, err = run(lambda h, n, b: send(h, 302, "", extra=(("Location", other.url),)))
        assert rc == 1 and other.seen == []
        assert KEY not in out + err
    finally:
        other.close()


@pytest.mark.parametrize("name,tail", [
    ("rpc-error", '{"jsonrpc":"2.0","id":2,"error":{"code":-1,"message":"bad ' + KEY + '"}}'),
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



def test_sse_by_content_type(run):
    sse = "event: message\ndata: " + TOOLS + "\n\n"
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, sse, "text/event-stream; charset=utf-8"))
    assert rc == 0 and json.loads(out)[0]["name"] == "ask"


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
    s, rc, out, err = run(lambda h, n, b: send(h, 500, "secret detail " + KEY))
    assert rc != 0 and "secret detail" not in out + err and KEY not in out + err


def test_url_override_only_localhost(run):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b), url="http://example.invalid/mcp")
    assert rc == 2 and s.seen == []


NEG = lambda v: '{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":%s}}' % v


@pytest.mark.parametrize("v", ['"1999-01-01"', '"' + KEY + '"', 'null', '7'])
def test_unsupported_protocol_version(run, v):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, init=NEG(v)))
    assert rc != 0 and len(s.seen) == 1 and KEY not in out + err


def test_missing_protocol_version(run):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, init='{"jsonrpc":"2.0","id":1,"result":{}}'))
    assert rc != 0 and len(s.seen) == 1


def test_older_supported_version_is_sent_back(run):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, init=NEG('"2025-03-26"')))
    assert rc == 0 and all(hdr["Mcp-Protocol-Version"] == "2025-03-26" for hdr, _ in s.seen[1:])
    assert "Mcp-Protocol-Version" not in s.seen[0][0]


def test_empty_session_id(run):
    def script(h, n, b):
        if n == 1: send(h, 200, INIT, extra=(("Mcp-Session-Id", ""),))
        else: good(h, n, b)
    s, rc, out, err = run(script)
    assert rc != 0 and len(s.seen) == 1


def test_no_session_id_is_fine(run):
    def script(h, n, b):
        if n == 1: send(h, 200, INIT, extra=())
        elif n == 2: send(h, 202, "", extra=())
        else: send(h, 200, TOOLS, extra=())
    s, rc, out, err = run(script)
    assert rc == 0 and all("Mcp-Session-Id" not in hdr for hdr, _ in s.seen)


def test_reflected_key_as_session_id_stays_out_of_argv(run):
    def script(h, n, b):
        if n == 1: send(h, 200, INIT, extra=(("Mcp-Session-Id", KEY),))
        else: good(h, n, b)
    s, rc, out, err = run(script)
    assert s.argv_hits == [] and KEY not in out + err


@pytest.mark.parametrize("name,tail", [
    ("dup-id", '{"jsonrpc":"2.0","id":2,"id":2,"result":{"tools":[{"name":"ask"}]}}'),
    ("dup-result", '{"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"ask"}]},"result":{"tools":[]}}'),
    ("dup-nested", '{"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"ask","name":"x"}]}}'),
])
def test_duplicate_members(run, name, tail):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, tail))
    assert rc != 0 and '"ask"' not in out


def test_sse_crlf(run):
    sse = ("event: message\r\ndata: " + TOOLS + "\r\n\r\n")
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, sse, "text/event-stream"))
    assert rc == 0 and '"ask"' in out


def test_sse_multiline_data(run):
    sse = 'data: {"jsonrpc":"2.0","id":2,\ndata: "result":{"tools":[{"name":"ask"}]}}\n\n'
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, sse, "text/event-stream"))
    assert rc == 0 and '"ask"' in out




def test_user_curlrc_ignored(run, tmp_path):
    if run.kind != "sh":
        pytest.skip("curl only")
    (tmp_path / ".curlrc").write_text('header = "X-From-Curlrc: 1"\n')
    s, rc, out, err = run(lambda h, n, b: good(h, n, b))
    assert rc == 0 and all("X-From-Curlrc" not in hdr for hdr, _ in s.seen)


def test_shell_needs_python3(run, tmp_path):
    if run.kind != "sh":
        pytest.skip("shell only")
    import shutil
    bindir = tmp_path / "bin"; bindir.mkdir()
    for t in ("bash", "curl", "sed", "tr", "cat", "wc", "tail", "mktemp", "rm", "dirname", "grep", "head", "cut", "iconv"):
        w = shutil.which(t)
        if w: (bindir / t).symlink_to(w)
    s, rc, out, err = run(lambda h, n, b: good(h, n, b), extra_env={"PATH": str(bindir)})
    assert rc == 2 and "python3 required" in err and s.seen == []



def test_backslash_key_rejected_and_not_echoed(run):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b), key="ab\\cd")
    assert rc == 2 and s.seen == [] and "ab\\cd" not in out + err


def test_content_type_with_key_stays_out_of_every_process_argv(run):
    # covers the parser process as well as curl: the server reflects the key in its Content-Type
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, init_ctype="application/json; note=" + KEY))
    assert rc == 0 and s.argv_hits == [] and KEY not in out + err
    assert KEY not in s.argv_log.read_text()  # recorder wrappers saw every argument of curl and the parser


def test_header_names_are_case_insensitive(run):
    def script(h, n, b):
        if n == 1: send(h, 200, INIT, extra=(("MCP-SESSION-ID", "s9"),), ctype_name="CONTENT-TYPE")
        elif n == 2: send(h, 202, "", extra=(("MCP-SESSION-ID", "s9"),))
        else: send(h, 200, "event: message\ndata: " + TOOLS + "\n\n", "text/event-stream", extra=(("MCP-SESSION-ID", "s9"),), ctype_name="CONTENT-TYPE")
    s, rc, out, err = run(script)
    assert rc == 0 and '"ask"' in out
    assert all(hdr["Mcp-Session-Id"] == "s9" for hdr, _ in s.seen[1:])


def test_media_type_case_and_spacing(run):
    sse = "data: " + TOOLS + "\n\n"
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, sse, "Text/Event-Stream ; charset=utf-8"))
    assert rc == 0 and '"ask"' in out


def _reply_with(text):
    return '{"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"ask","description":"%s"}]}}' % text


@pytest.mark.parametrize("name,text", [
    ("plain", "echo " + KEY),
    ("escaped", "\\u0070dev_" + KEY[5:]),
    ("after-newline", "a\\n" + KEY),
])
def test_reply_holding_the_key_prints_nothing_but_the_notice(run, name, text):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, _reply_with(text)))
    assert rc == 1 and out == "" and err.strip() == LEAK and KEY not in out + err


def test_error_reply_holding_the_key_prints_only_the_notice(run):
    tail = '{"jsonrpc":"2.0","id":2,"error":{"code":-1,"message":"k=\\u0070dev_' + KEY[5:] + '"}}'
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, tail))
    assert rc == 1 and out == "" and "server returned an error (code -1)" in err
    assert KEY not in out + err


@pytest.mark.parametrize("k", ["key", "error", "localhost", "result", "nSECRET", "12345", "true", "pdev_", "pdev_" + "a" * 31,
                               "xdev_" + "a" * 40, "pdev_" + "a" * 257, "pdev_" + "a" * 31 + ".", "ab\\cd"])
def test_only_the_issued_key_format_is_accepted(run, k):
    # short or common-word keys (the old collision cases) never run: fixed error, exit 2, no request
    s, rc, out, err = run(lambda h, n, b: good(h, n, b), key=k)
    assert rc == 2 and s.seen == [] and out == "" and "not a Pauhu developer key" in err and "Traceback" not in err


@pytest.mark.parametrize("k", ["pdev_" + "a" * 32, "pdev_" + "A1_-" * 8, "pdev_" + "z" * 256])
def test_issued_key_format_accepted(run, k):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b), key=k)
    assert rc == 0 and json.loads(out)[0]["name"] == "ask" and s.seen[0][0]["Authorization"] == "Bearer " + k


def test_output_is_valid_json_when_reply_text_looks_like_the_old_marker(run):
    # a reply holding "a***b" or backslashes must still print valid JSON, unmodified
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, _reply_with("a\\\\***\\nb")))
    assert rc == 0 and json.loads(out)[0]["description"] == "a\\***\nb"


@pytest.mark.parametrize("cut", [499, 500, 501])
def test_key_straddling_the_old_error_cut_is_never_printed(run, cut):
    # the key starts so that the old 500-char cut fell inside it; server error text must not be printed at all
    pad = "x" * (cut - len('{"code": -7, "message": "') - len(KEY) // 2)
    tail = '{"jsonrpc":"2.0","id":2,"error":{"code":-7,"message":"%s%s"}}' % (pad, KEY)
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, tail))
    assert rc == 1 and out == "" and KEY[:-1] not in err and KEY[:20] not in err and "xxxx" not in err
    assert "server returned an error (code -7)" in err


def test_error_text_from_server_not_shown(run):
    tail = '{"jsonrpc":"2.0","id":2,"error":{"code":-32001,"message":"internal detail"}}'
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, tail))
    assert rc == 1 and "internal detail" not in err and "(code -32001)" in err
