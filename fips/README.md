# FIPS 140-3 mode

Use this when you need ML-KEM-1024 and ML-DSA-87 from a FIPS 140-3 validated module, today, without waiting for a lab.

It builds the AWS-LC Cryptographic Module 4.0.0 (NIST CMVP certificate #5595, FIPS 140-3 Level 1, active until 2031-11-18) from the exact source its Security Policy names, the way that policy's section 11.1 says, and gives you a small Python binding that refuses to run outside approved mode.

## Steps

```sh
bash fips/build.sh "$HOME/aws-lc-fips"          # prints FIPS_MODULE=MET
export PQC_FIPS_LIB="$HOME/aws-lc-fips/aws-lc-1276fc7d9cd0f509000294e9657914c3a23e65d2/build/crypto/libcrypto.so"
python3 -I fips/bench.py "$PQC_FIPS_LIB"     # prints PQC_BENCH=MET
python3 -m pytest -q tests/test_fips_module.py
```

`build.sh` checks the source zip's SHA-256, extracts it into an empty directory (it refuses to reuse an old tree), builds with `-DFIPS=1` and make as the policy says, then checks that `bssl isfips` prints 1, the version is `AWS-LC FIPS 4.0.0`, and `nm` shows the module dynamically linked. Any mismatch prints `FIPS_MODULE=MISS` and stops.

```python
# run from the repository root: PYTHONPATH=fips python3 example.py
import os
from pqc_fips import Module
m = Module(os.environ["PQC_FIPS_LIB"])       # refuses another version or non-FIPS mode
pk, sk = m.mlkem1024_keygen()
ct, ss = m.mlkem1024_encaps(pk)
assert m.mlkem1024_decaps(sk, ct) == ss
```

Every key, encapsulation, decapsulation, signature and verification call is checked with the module's own service indicator; a call it does not count as approved raises `NotApproved`.

## What the bench checks

| Line | Meaning |
| --- | --- |
| `APPROVED_MODE` | Validated version, FIPS mode on, every call approved |
| `ACVP_MLKEM_DECAP` | NIST ACVP ML-KEM-1024 decapsulation vectors, including implicit rejection |
| `MLKEM_TAMPER` | A changed ciphertext never gives the original secret |
| `MLDSA_TAMPER` | A changed message or signature never verifies |
| `MLKEM_TIMING` | Valid vs invalid ciphertext decapsulation, Welch t below 10 (a screen, not a proof of constant time) |

## What you can and cannot claim

- You may say: "uses the FIPS 140-3 validated AWS-LC Cryptographic Module (CMVP #5595) in approved mode".
- The certificate's tested operating environments are Amazon Linux 2023 on the hosts it lists. On another OS or CPU you run the validated source, but your platform is outside the certificate. If an auditor needs certificate coverage on your platform, run on a listed environment.
- This repository, its bench and its binding are not validated, and passing the bench is not a certificate. Only NIST CMVP issues FIPS 140-3 validation.
- Check the certificate yourself: https://csrc.nist.gov/projects/cryptographic-module-validation-program/certificate/5595
