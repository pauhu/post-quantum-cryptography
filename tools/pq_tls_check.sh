#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Pauhu Ltd
# Read-only: does each host negotiate a hybrid post-quantum TLS key exchange?
# Usage: tools/pq_tls_check.sh host[:port] ...
# Prints one line per host, then PQ_TLS=MET (exit 0) only if every host
# negotiated an ML-KEM hybrid group. Anything else, including an error,
# a timeout or a probe too old to offer ML-KEM, prints PQ_TLS=MISS (exit 1).
set -uo pipefail
GROUPS_OFFER="${PQ_GROUPS:-X25519MLKEM768:SecP384r1MLKEM1024:SecP256r1MLKEM768}"
[ "$#" -ge 1 ] || { echo "usage: $0 host[:port] ..." >&2; exit 2; }

ver=$(openssl version 2>/dev/null | awk '{print $2}')
major=${ver%%.*}; rest=${ver#*.}; minor=${rest%%.*}
if ! [[ "$major" =~ ^[0-9]+$ && "$minor" =~ ^[0-9]+$ ]] || [ "$major" -lt 3 ] || { [ "$major" -eq 3 ] && [ "$minor" -lt 5 ]; }; then
  echo "host=* PQ=MISS reason=probe_unsupported openssl=${ver:-none} (needs 3.5 or newer)"
  echo "PQ_TLS=MISS"; exit 1
fi

ok=1
for target in "$@"; do
  if ! [[ "$target" =~ ^[A-Za-z0-9.-]+(:[0-9]{1,5})?$ ]]; then
    echo "host=$target PQ=MISS reason=bad_host"; ok=0; continue
  fi
  host=${target%%:*}; port=443; [[ "$target" == *:* ]] && port=${target##*:}
  out=$(timeout 15 openssl s_client -connect "$host:$port" -servername "$host" \
        -tls1_3 -groups "$GROUPS_OFFER" -brief </dev/null 2>&1); rc=$?
  group=$(printf '%s\n' "$out" | sed -n 's/.*[Nn]egotiated TLS1.3 group: *\([A-Za-z0-9]*\).*/\1/p' | sed -n 1p)
  if [ "$rc" -ne 0 ] && [ -z "$group" ]; then
    echo "host=$host:$port PQ=MISS reason=no_handshake"; ok=0
  elif [ "$rc" -ne 0 ]; then
    echo "host=$host:$port PQ=MISS reason=probe_failed rc=$rc group=$group"; ok=0
  elif [[ ":$GROUPS_OFFER:" == *":$group:"* && "$group" == *MLKEM* ]]; then
    echo "host=$host:$port PQ=MET group=$group"
  else
    echo "host=$host:$port PQ=MISS group=${group:-unknown}"; ok=0
  fi
done
if [ "$ok" -eq 1 ]; then echo "PQ_TLS=MET"; exit 0; fi
echo "PQ_TLS=MISS"; exit 1
