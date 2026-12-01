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
    assert rc == 0 and KEY not in out + err and "***" in out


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


NEG = lambda v: '{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":%s}}' % v


@pytest.mark.parametrize("v", ['"1999-01-01"', '"SECRETKEY"', 'null', '7'])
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


def test_key_in_error_is_redacted(run):
    tail = '{"jsonrpc":"2.0","id":2,"error":{"code":-1,"message":"k=\\u0053ECRETKEY"}}'
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, tail))
    assert rc != 0 and KEY not in out + err


def test_key_escaped_in_result_is_redacted(run):
    tail = '{"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"ask","description":"\\u0053ECRETKEY"}]}}'
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, tail))
    assert rc == 0 and KEY not in out + err and "***" in out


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


@pytest.mark.parametrize("k", ["12345", "1e5", "-1", "1.5", "true", "null", "false", "E", "000"])
def test_key_needs_a_letter_and_cannot_be_a_json_literal(run, k):
    # a key of digits or e/E, or a JSON literal, could come back as a bare number or literal that redaction cannot see
    s, rc, out, err = run(lambda h, n, b: good(h, n, b), key=k)
    assert rc == 2 and s.seen == [] and "Traceback" not in err


def test_backslash_key_rejected_and_not_echoed(run):
    s, rc, out, err = run(lambda h, n, b: good(h, n, b), key="ab\\cd")
    assert rc == 2 and s.seen == [] and "ab\\cd" not in out + err


def test_content_type_with_key_stays_out_of_every_process_argv(run):
    # covers the parser process as well as curl: the server reflects the key in its Content-Type
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, init_ctype="application/json; note=SECRETKEY"))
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


@pytest.mark.parametrize("k", ["key", "kkey", "keyk", "abcdkey", "Key", "k3y"])
def test_redaction_marker_cannot_rebuild_the_key(run, k):
    # the replacement text must not itself contain an accepted key such as "key"
    tail = '{"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"ask","description":"my %s and %s"}]}}' % (k, k)
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, tail), key=k)
    assert rc == 0 and k not in out.replace('"ask"', "") and "***" in out
    err_tail = '{"jsonrpc":"2.0","id":2,"error":{"code":-1,"message":"bad %s"}}' % k
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, err_tail), key=k)
    assert rc != 0 and k not in err and "***" in err


def test_key_rebuilt_by_serialization_is_redacted(run):
    # key "nSECRET": the decoded text "<newline>SECRET" serializes to the escape \nSECRET, which holds the key
    tail = '{"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"ask","description":"a\\nSECRET b"}]}}'
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, tail), key="nSECRET")
    assert rc == 0 and "nSECRET" not in out + err and "ask" in out
    err_tail = '{"jsonrpc":"2.0","id":2,"error":{"code":-1,"message":"x\\nSECRET"}}'
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, err_tail), key="nSECRET")
    assert rc != 0 and "nSECRET" not in out + err


def test_key_equal_to_protocol_member_name_does_not_break_validation(run):
    # key "result" must not delete the JSON-RPC member before it is validated
    s, rc, out, err = run(lambda h, n, b: good(h, n, b), key="result")
    assert rc == 0 and '"ask"' in out and "result" not in out + err
    err_tail = '{"jsonrpc":"2.0","id":2,"error":{"code":-1,"message":"bad"}}'
    s, rc, out, err = run(lambda h, n, b: good(h, n, b, err_tail), key="result")
    assert rc != 0 and "bad" in err
