"""PQC bench: run checks against the FIPS module and print one MET/MISS line each.

Usage: python3 -I fips/bench.py <path to libcrypto.so>

This is a self-check, not a certificate. Only an accredited lab and NIST CMVP
issue FIPS 140-3 validation; this bench shows that the module you built is the
validated version, runs in approved mode and gives the NIST answers.

Checks:
  APPROVED_MODE     version is AWS-LC FIPS 4.0.0, FIPS mode on, every call approved
  ACVP_MLKEM_DECAP  NIST ACVP ML-KEM-1024 decapsulation vectors give the NIST secret
  MLKEM_TAMPER      a changed ciphertext never yields the original secret
  MLDSA_TAMPER      a changed message or signature never verifies
  MLKEM_TIMING      decaps of valid vs invalid ciphertexts: Welch t below 10
                    (a dudect-style screen; passing it does not prove constant time)
"""
import json
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pqc_fips  # noqa: E402

VECTORS = Path(__import__("os").environ.get("PQC_VECTORS") or Path(__file__).resolve().parent.parent / "tests" / "vectors" / "acvp-cnsa2.json")


def line(name, ok, why=""):
    print(f"{name}={'MET' if ok else 'MISS'}" + (f" reason={why}" if why and not ok else ""))
    return ok


def main(lib):
    results = []
    try:
        m = pqc_fips.Module(lib)
    except pqc_fips.FipsModuleError as e:
        line("APPROVED_MODE", False, str(e).replace(" ", "_"))
        print("PQC_BENCH=MISS")
        return 1
    try:
        vec = json.loads(VECTORS.read_text())
        ok, n = True, 0
        for v in vec["kemDecap"]:
            dk, c, k = (bytes.fromhex(v[x]) for x in ("dk", "c", "k"))
            if len(dk) != 3168:
                continue
            ok &= m.mlkem1024_decaps(dk, c) == k
            n += 1
        results.append(line("ACVP_MLKEM_DECAP", ok and n > 0, f"secret_mismatch_or_no_vectors_n={n}"))

        pk, sk = m.mlkem1024_keygen()
        tamper_ok = True
        for i in range(32):
            ct, ss = m.mlkem1024_encaps(pk)
            pos = random.randrange(len(ct))
            bad = ct[:pos] + bytes([ct[pos] ^ (1 << random.randrange(8))]) + ct[pos + 1:]
            tamper_ok &= m.mlkem1024_decaps(sk, bad) != ss
        results.append(line("MLKEM_TAMPER", tamper_ok, "tampered_ct_gave_secret"))

        dpk, dsk = m.mldsa87_keygen()
        sig = m.mldsa87_sign(dsk, b"bench message")
        bad_sig = bytes([sig[0] ^ 1]) + sig[1:]
        dsa_ok = (m.mldsa87_verify(dpk, b"bench message", sig)
                  and not m.mldsa87_verify(dpk, b"bench messagf", sig)
                  and not m.mldsa87_verify(dpk, b"bench message", bad_sig))
        results.append(line("MLDSA_TAMPER", dsa_ok, "tampered_input_verified"))

        ct, _ = m.mlkem1024_encaps(pk)
        rnd = bytes(random.randrange(256) for _ in range(len(ct)))
        a, b = [], []
        for _ in range(3000):
            for cls in random.sample((0, 1), 2):
                x = ct if cls == 0 else rnd
                t0 = time.perf_counter_ns()
                m.mlkem1024_decaps(sk, x)
                (a if cls == 0 else b).append(time.perf_counter_ns() - t0)
        cut = sorted(a + b)[int(0.9 * (len(a) + len(b)))]
        a = [x for x in a if x < cut]
        b = [x for x in b if x < cut]
        se = (statistics.variance(a) / len(a) + statistics.variance(b) / len(b)) ** 0.5
        t = abs(statistics.mean(a) - statistics.mean(b)) / se if se else 0.0
        results.append(line("MLKEM_TIMING", t < 10, f"welch_t={t:.1f}"))
        print(f"MLKEM_TIMING_T={t:.2f}")

        results.append(line("APPROVED_MODE", True))
    except pqc_fips.NotApproved as e:
        results.append(line("APPROVED_MODE", False, str(e).replace(" ", "_")))
    print("PQC_BENCH=" + ("MET" if results and all(results) else "MISS"))
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: bench.py <libcrypto.so>")
    sys.exit(main(sys.argv[1]))
