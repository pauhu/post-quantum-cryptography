"""Tests for fips/pqc_fips.py, the binding to the AWS-LC FIPS 4.0.0 module.

Build the module with fips/build.sh, then run with PQC_FIPS_LIB set to the
built libcrypto.so. Without it, the module tests are skipped and only the
refusal tests run.
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "fips"))
import pqc_fips  # noqa: E402

LIB = os.environ.get("PQC_FIPS_LIB")
needs_module = pytest.mark.skipif(not LIB, reason="PQC_FIPS_LIB not set; run fips/build.sh")


def test_missing_library_is_refused():
    with pytest.raises(pqc_fips.FipsModuleError, match="not found"):
        pqc_fips.Module("/nonexistent/libcrypto.so")


@needs_module
def test_module_reports_validated_version_and_fips_mode():
    m = pqc_fips.Module(LIB)
    assert m.version == "AWS-LC FIPS 4.0.0"
    assert m.fips_mode is True


@needs_module
def test_wrong_version_is_refused():
    with pytest.raises(pqc_fips.FipsModuleError, match="version"):
        pqc_fips.Module(LIB, expected_version="AWS-LC FIPS 9.9.9")


@needs_module
def test_mlkem1024_roundtrip_is_approved():
    m = pqc_fips.Module(LIB)
    pk, sk = m.mlkem1024_keygen()
    assert (len(pk), len(sk)) == (1568, 3168)
    ct, ss = m.mlkem1024_encaps(pk)
    assert (len(ct), len(ss)) == (1568, 32)
    assert m.mlkem1024_decaps(sk, ct) == ss


@needs_module
def test_mlkem1024_tampered_ciphertext_gives_other_secret():
    m = pqc_fips.Module(LIB)
    pk, sk = m.mlkem1024_keygen()
    ct, ss = m.mlkem1024_encaps(pk)
    bad = bytes([ct[0] ^ 1]) + ct[1:]
    assert m.mlkem1024_decaps(sk, bad) != ss


@needs_module
def test_mldsa87_sign_verify_is_approved():
    m = pqc_fips.Module(LIB)
    pk, sk = m.mldsa87_keygen()
    assert len(pk) == 2592
    sig = m.mldsa87_sign(sk, b"hello")
    assert len(sig) == 4627
    assert m.mldsa87_verify(pk, b"hello", sig) is True


@needs_module
def test_mldsa87_rejects_changed_message():
    m = pqc_fips.Module(LIB)
    pk, sk = m.mldsa87_keygen()
    sig = m.mldsa87_sign(sk, b"hello")
    assert m.mldsa87_verify(pk, b"hellp", sig) is False


@needs_module
def test_bench_prints_met_for_every_check():
    import subprocess
    root = Path(__file__).resolve().parent.parent
    out = subprocess.run([sys.executable, "-I", str(root / "fips" / "bench.py"), LIB],
                         capture_output=True, text=True, timeout=600)
    lines = out.stdout.splitlines()
    assert out.returncode == 0, out.stdout + out.stderr
    for check in ("ACVP_MLKEM_DECAP", "MLKEM_TAMPER", "MLDSA_TAMPER", "MLKEM_TIMING", "APPROVED_MODE"):
        assert f"{check}=MET" in lines
    assert lines[-1] == "PQC_BENCH=MET"
