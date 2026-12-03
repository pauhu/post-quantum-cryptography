# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Pauhu Ltd
# The check runs against a stub openssl so these tests need no network.
import os, stat, subprocess, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
CHECK = ROOT / "tools" / "pq_tls_check.sh"

def run(tmp_path, version, sclient_out, sclient_rc=0, hosts=("example.org",)):
    stub = tmp_path / "openssl"
    stub.write_text(f"""#!/bin/sh
if [ "$1" = version ]; then echo '{version}'; exit 0; fi
cat <<'X'
{sclient_out}
X
exit {sclient_rc}
""")
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}")
    p = subprocess.run(["bash", str(CHECK), *hosts], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
    return p.returncode, p.stdout

def test_met_when_hybrid_negotiated(tmp_path):
    rc, out = run(tmp_path, "OpenSSL 3.5.0 8 Apr 2025", "Negotiated TLS1.3 group: X25519MLKEM768\nProtocol  : TLSv1.3")
    assert rc == 0 and out.strip().splitlines()[-1] == "PQ_TLS=MET"

def test_miss_when_classical_group(tmp_path):
    rc, out = run(tmp_path, "OpenSSL 3.5.0 8 Apr 2025", "Negotiated TLS1.3 group: X25519\nProtocol  : TLSv1.3")
    assert rc == 1 and "PQ_TLS=MISS" in out and "group=X25519" in out

def test_miss_when_probe_too_old(tmp_path):
    rc, out = run(tmp_path, "OpenSSL 3.0.2 15 Mar 2022", "")
    assert rc == 1 and "reason=probe_unsupported" in out

def test_miss_on_connect_error(tmp_path):
    rc, out = run(tmp_path, "OpenSSL 3.5.0 8 Apr 2025", "connect:errno=111", sclient_rc=1)
    assert rc == 1 and "reason=no_handshake" in out

def test_one_bad_host_fails_all(tmp_path):
    rc, out = run(tmp_path, "OpenSSL 3.5.0 8 Apr 2025", "Negotiated TLS1.3 group: X25519MLKEM768", hosts=("a.example", "bad host;rm"))
    assert rc == 1 and "reason=bad_host" in out


def test_miss_when_group_printed_but_probe_failed(tmp_path):
    rc, out = run(tmp_path, "OpenSSL 3.5.0 8 Apr 2025", "Negotiated TLS1.3 group: X25519MLKEM768", sclient_rc=124)
    assert rc == 1 and "PQ_TLS=MISS" in out and "reason=probe_failed" in out


def test_miss_on_unlisted_mlkem_like_group(tmp_path):
    rc, out = run(tmp_path, "OpenSSL 3.5.0 8 Apr 2025", "Negotiated TLS1.3 group: FakeMLKEM1")
    assert rc == 1 and "PQ_TLS=MISS" in out
