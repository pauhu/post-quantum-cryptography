#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Pauhu Ltd
# Pauhu connection quickstart: lists the tools the Pauhu demo backend offers; listing works without a key.
# Answers need a free Pauhu developer key in PAUHU_DEV_KEY; if it is set it is sent as a bearer header.
# curl does the transport; python3 (quickstart.py --parse) reads every reply. Every header, the key included,
# goes through a private header file, never on the curl command line.
set -euo pipefail
export LC_ALL=C
umask 077
if ! command -v python3 >/dev/null 2>&1; then echo "error: python3 required (it reads the server replies)" >&2; exit 2; fi
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
KEY="${PAUHU_DEV_KEY:-}"
HELP="Answers need a free Pauhu developer key: sign in with GitHub at https://api.pauhu.dev/v1/dev/github/start (terms: https://pauhu.dev/developer-terms/). Set it in your own shell as PAUHU_DEV_KEY."
die() { local m="error: $1"; if [ -n "$KEY" ] && [[ "$m" == *"$KEY"* ]]; then m="reply contained your key; not shown"; fi; echo "$m" >&2; exit "${2:-1}"; }
if [ -n "$KEY" ]; then
  [[ "$KEY" =~ ^pdev_[A-Za-z0-9_-]{32,256}$ ]] \
    || { echo "error: PAUHU_DEV_KEY is not a Pauhu developer key (pdev_ then 32 or more letters, digits, - or _). $HELP" >&2; exit 2; }  # fixed text, never echoes the rejected value
fi
U=https://api.pauhu.ai/mcp
if [ -n "${PAUHU_MCP_URL:-}" ] && [ "$PAUHU_MCP_URL" != "$U" ]; then
  [[ "$PAUHU_MCP_URL" =~ ^http://localhost:[0-9]+/ ]] || die "PAUHU_MCP_URL may only point at http://localhost:<port>/ (for tests)" 2
  U=$PAUHU_MCP_URL
fi
[ -n "$KEY" ] || echo "note: no PAUHU_DEV_KEY set; listing tools only. $HELP" >&2
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
SID=""; PROTO=""; CODE=""
req() { # $1 = JSON body; leaves $D/h (reply headers), $D/b (reply body) and CODE
  { echo "Content-Type: application/json"; echo "Accept: application/json, text/event-stream"
    [ -n "$KEY" ] && echo "Authorization: Bearer $KEY"
    [ -n "$SID" ] && echo "Mcp-Session-Id: $SID"
    [ -n "$PROTO" ] && echo "MCP-Protocol-Version: $PROTO"
    true; } > "$D/auth"
  printf '%s' "$1" > "$D/req"
  CODE=$(curl -q -sS --proto =http,https --max-time 120 --max-filesize 8388608 -D "$D/h" -o "$D/b" -w '%{http_code}' \
    -H "@$D/auth" --data-binary "@$D/req" "$U" 2>/dev/null) || die "cannot reach the server, or the reply was too large or too slow"
  [ "$(wc -c < "$D/b")" -le 8388608 ] || die "the server reply is too large"
}
hdr() { tr -d '\r' < "$D/h" | grep -i "^$1:" | tail -n 1 | sed 's/^[^:]*:[[:space:]]*//' || true; }
# The raw Content-Type never leaves this script: only the fixed selector json or sse goes to the parser.
kind() { case "$(hdr content-type | tr 'A-Z' 'a-z' | cut -d';' -f1 | tr -d ' \t')" in text/event-stream) echo sse ;; *) echo json ;; esac; }
status() { case "$CODE" in 200) ;; 3??) die "the server tried to redirect; refused so the key goes to one place only" ;; *) die "HTTP $CODE" ;; esac; }
parse() { python3 -I "$HERE/quickstart.py" --parse "$1" "$(kind)" < "$D/b"; }  # strict: UTF-8, JSON-RPC, SSE, shapes; prints JSON or nothing
req '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"pauhu-quickstart","version":"0.1.0"}}}'
status
PROTO=$(parse 1) || exit 1
[[ "$PROTO" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || die "the server sent no usable protocol version"
if tr -d '\r' < "$D/h" | grep -qi '^mcp-session-id:'; then
  SID=$(hdr mcp-session-id)
  [[ "$SID" =~ ^[\!-\~]{1,256}$ ]] || die "the server sent an unusable session id"
fi
req '{"jsonrpc":"2.0","method":"notifications/initialized"}'
if [ "$CODE" != 202 ] || [ -s "$D/b" ]; then die "the server did not answer the notification with an empty 202"; fi
req '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
status
parse 2
