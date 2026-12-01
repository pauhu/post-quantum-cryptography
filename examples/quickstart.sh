#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Pauhu Ltd
# Pauhu connection quickstart: lists the tools the Pauhu demo backend offers; listing works without a key.
# Answers need a free Pauhu developer key in PAUHU_DEV_KEY; if it is set it is sent as a bearer header
# through a private header file, never on the curl command line.
set -euo pipefail
export LC_ALL=C
umask 077
KEY="${PAUHU_DEV_KEY:-}"
HELP="Answers need a free Pauhu developer key: sign in with GitHub at https://api.pauhu.ai/v1/dev/github/start (terms: https://pauhu.dev/developer-terms/). Set it in your own shell as PAUHU_DEV_KEY."
die() { local m="$1"; [ -n "$KEY" ] && m="${m//"$KEY"/[key]}"; echo "error: $m" >&2; exit "${2:-1}"; }
if [ -n "$KEY" ] && ! [[ "$KEY" =~ ^[\!-\~]+$ ]]; then die "PAUHU_DEV_KEY has characters that cannot go in a header. $HELP" 2; fi
U=https://mcp.pauhu.ai/mcp
if [ -n "${PAUHU_MCP_URL:-}" ] && [ "$PAUHU_MCP_URL" != "$U" ]; then
  [[ "$PAUHU_MCP_URL" =~ ^http://localhost:[0-9]+/ ]] || die "PAUHU_MCP_URL may only point at http://localhost:<port>/ (for tests)" 2
  U=$PAUHU_MCP_URL
fi
[ -n "$KEY" ] || echo "note: no PAUHU_DEV_KEY set; listing tools only. $HELP" >&2
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
AUTH=()
if [ -n "$KEY" ]; then printf 'Authorization: Bearer %s\n' "$KEY" > "$D/auth"; AUTH=(-H "@$D/auth"); fi
SID=""; PROTO=""; CODE=""
req() { # $1 = JSON body; leaves $D/h (headers), $D/b (body) and CODE
  local extra=()
  [ -n "$SID" ] && extra+=(-H "Mcp-Session-Id: $SID")
  [ -n "$PROTO" ] && extra+=(-H "MCP-Protocol-Version: $PROTO")
  printf '%s' "$1" > "$D/req"
  CODE=$(curl -q -sS --proto =http,https --max-time 120 --max-filesize 8388608 -D "$D/h" -o "$D/b" -w '%{http_code}' \
    ${AUTH[@]+"${AUTH[@]}"} -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
    ${extra[@]+"${extra[@]}"} --data-binary "@$D/req" "$U" 2>"$D/e") || die "cannot reach the server, or the reply was too large or too slow"
  [ "$(wc -c < "$D/b")" -le 8388608 ] || die "the server reply is too large"
  iconv -f UTF-8 -t UTF-8 < "$D/b" > /dev/null 2>&1 || die "the server reply is not UTF-8"
}
ctype() { tr -d '\r' < "$D/h" | sed -n 's/^[Cc]ontent-[Tt]ype:[[:space:]]*//p' | tail -n 1 | cut -d';' -f1 | tr 'A-Z' 'a-z' | tr -d ' '; }
# Prints the JSON-RPC message text of the last reply: server-sent events only when the Content-Type says so.
msgs() {
  if [ "$(ctype)" = "text/event-stream" ]; then tr -d '\r' < "$D/b" | sed -n 's/^data: \{0,1\}//p'; else cat "$D/b"; fi
}
# Checks the reply for id $1 and prints its result. Strict with python3; a conservative text check without it.
check() {
  local id="$1" out
  case "$CODE" in 200) ;; 3??) die "the server tried to redirect; refused so the key goes to one place only" ;; *) die "HTTP $CODE" ;; esac
  if [ "$(ctype)" = "text/event-stream" ] && [ -n "$(tail -c 2 "$D/b" | tr -d '\n')" ]; then die "incomplete event stream"; fi
  if command -v python3 >/dev/null 2>&1; then
    msgs | python3 -I -c '
import json, sys
want = int(sys.argv[1]); t = sys.stdin.read(); found = []
def bad(c): raise ValueError(c)
try:
    decoder = json.JSONDecoder(parse_constant=bad)
    s = t.strip(); i = 0
    while i < len(s):
        v, j = decoder.raw_decode(s, i); i = j
        while i < len(s) and s[i].isspace(): i += 1
        for x in v if isinstance(v, list) else [v]:
            if not isinstance(x, dict) or x.get("jsonrpc") != "2.0": print("the server sent a message that is not JSON-RPC 2.0"); sys.exit(1)
            if "method" not in x and type(x.get("id")) is int and x["id"] == want: found.append(x)
except (ValueError, RecursionError): print("unreadable reply"); sys.exit(1)
if len(found) != 1: print("the server sent no single reply for this request"); sys.exit(1)
f = found[0]
if ("error" in f) == ("result" in f): print("the server reply must hold exactly one of result and error"); sys.exit(1)
if "error" in f: print(json.dumps(f["error"])[:500]); sys.exit(1)
r = f["result"]
if not isinstance(r, dict): print("the server result is not an object"); sys.exit(1)
if want == 2:
    t = r.get("tools")
    if not isinstance(t, list) or not all(isinstance(x, dict) and isinstance(x.get("name"), str) and x["name"] for x in t): print("the tool list has an unexpected shape"); sys.exit(1)
    r = t
print(json.dumps(r, indent=2, ensure_ascii=False))
' "$id" > "$D/ok" || die "$(cat "$D/ok")"
    cat "$D/ok"
  else
    out=$(msgs)
    if printf '%s' "$out" | grep -Eq '"error"[[:space:]]*:'; then die "the server replied with an error"; fi
    printf '%s' "$out" | grep -Eq "\"id\"[[:space:]]*:[[:space:]]*$id[[:space:],}]" || die "the server sent no reply for this request"
    printf '%s' "$out" | grep -Eq '"result"[[:space:]]*:' || die "the server reply has no result"
    if [ "$id" = 2 ]; then printf '%s' "$out" | grep -Eq '"tools"[[:space:]]*:[[:space:]]*\[' || die "the tool list has an unexpected shape"; fi
    printf '%s\n' "$out"
  fi
}
req '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"pauhu-quickstart","version":"0.1.0"}}}'
check 1 > "$D/init"
SID=$(tr -d '\r' < "$D/h" | sed -n 's/^[Mm]cp-[Ss]ession-[Ii]d:[[:space:]]*//p' | tail -n 1)
if [ -n "$SID" ] && ! [[ "$SID" =~ ^[\!-\~]{1,256}$ ]]; then die "the server sent an unusable session id"; fi
PROTO=$(sed -n 's/.*"protocolVersion"[[:space:]]*:[[:space:]]*"\([!-~]*\)".*/\1/p' "$D/init" | tr -d '"' | head -n 1 || true)
[ -n "$PROTO" ] || PROTO=2025-06-18
req '{"jsonrpc":"2.0","method":"notifications/initialized"}'
if [ "$CODE" != 202 ] || [ -s "$D/b" ]; then die "the server did not answer the notification with an empty 202"; fi
req '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
OUT=$(check 2)
if [ -n "$KEY" ]; then OUT="${OUT//"$KEY"/[key]}"; fi
printf '%s\n' "$OUT"
