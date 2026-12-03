---
name: cnsa2-migration
description: Move a system's cryptography to the NSA CNSA 2.0 suite component by component, with an inventory, a tested rollback and a live readback for every change. Use when asked to upgrade TLS, SSH, VPN, signing, hashing or encryption at rest to CNSA 2.0 or post-quantum algorithms, or to audit how far a system is from CNSA 2.0.
license: Apache-2.0
---

# CNSA 2.0 migration

Move the system to the CNSA 2.0 suite (NSA Commercial National Security Algorithm Suite 2.0), component by component, with a tested rollback for every change.

## Target algorithms

- Key establishment: ML-KEM-1024 (FIPS 203). Hybrid with P-384 is fine while you transition.
- Signatures: ML-DSA-87 (FIPS 204). For firmware and software signing, use LMS or XMSS (SP 800-208).
- Symmetric encryption: AES-256 (GCM).
- Hashing: SHA-384 or SHA-512.
- Interim CNSA 1.0 fallback where post-quantum is not available yet: ECDH/ECDSA P-384, RSA 3072 or longer.

## 1. Inventory first, read-only

List every place the system uses cryptography: TLS endpoints, SSH, VPN or tunnels, database connections, JWT and API tokens, webhooks, signed receipts or artifacts, password hashing, checksums, encryption at rest, key storage, and third-party providers. For each one, record the algorithms measured on the running system (probe it, don't read the config), the library and its version, whether CNSA 2.0 is supported today (yes or no, and why), the change needed, the rollback step, and who owns it.

## 2. Classify each component

Mark each one as: can move now; blocked by a library or upstream gap (name the version that would fix it); or blocked externally, by a certificate authority, a provider, or a protocol fixed by design. Never claim compliance for a component you have not measured.

## 3. Never downgrade

If a component already uses a hybrid post-quantum key exchange (for example sntrup761 or ML-KEM-768 hybrids), keep it first in the order. Replacing it with a classical-only CNSA 1.0 algorithm is a regression.

## 4. Stay compatible

Old signatures, receipts, checksums and stored ciphertext must still verify and decrypt. Add the new algorithm alongside the old one (dual hash, dual signature). Write new data with the new algorithm and keep a verify-only path for old data. Do not break clients that cannot negotiate the new algorithms yet, such as browsers.

## 5. Every change ships as three pieces

First, the apply step: back up the original, make the change, reload. Second, a separate rollback step that restores the backup and reloads; test it before you apply. Third, a readback check that probes the live system and prints `CNSA_<COMPONENT>=MISS` before the change and `MET` after. For remote access (SSH, VPN), keep the current session open, test a fresh login, and revert automatically if that login fails.

## 6. Review and rollout

Make one logical change per review, read by someone other than the author. Roll out to a single component or host first, then the rest, and re-run the readback after each step. Report the true state: planned, tested, deployed, verified live.

## Deliver

The inventory table; the apply, rollback and readback scripts for each component that can move now; and a list of blockers, each with what would unblock it.
