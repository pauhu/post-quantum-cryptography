---
name: cnsa2-migration
description: Move a system's cryptography to the NSA CNSA 2.0 suite component by component, with an inventory, a tested rollback and a live readback for every change. Use when asked to upgrade TLS, SSH, VPN, signing, hashing or encryption at rest to CNSA 2.0 or post-quantum algorithms, or to audit how far a system is from CNSA 2.0.
license: Apache-2.0
---

# CNSA 2.0 migration

Move the system to the CNSA 2.0 suite (NSA Commercial National Security Algorithm Suite 2.0), component by component, with a tested rollback for every change.

## Target algorithms

Source of truth: NSA's CNSA 2.0 advisory and FAQ, and CNSSP 15. Read the current versions before starting; this list is a summary.

- Key establishment: ML-KEM-1024 (FIPS 203). A hybrid (ML-KEM-1024 with P-384) counts only where the protocol has a published, approved construction for it; otherwise report it as transitional, not as CNSA 2.0.
- Signatures: ML-DSA-87 (FIPS 204). For firmware and software signing, LMS or XMSS (SP 800-208), single-tree only (not HSS or XMSS^MT), with signing state kept in hardware.
- Symmetric encryption: AES-256 (GCM is one valid mode; never reuse a nonce).
- Hashing: SHA-384 or SHA-512.
- Interim CNSA 1.0 fallback where post-quantum is not available yet: ECDH/ECDSA P-384, RSA 3072 or longer. These are classical and not quantum-resistant; list them as a gap with a date to replace them.

## 1. Inventory first, read-only

List every place the system uses cryptography: TLS endpoints, SSH, VPN or tunnels, database connections, JWT and API tokens, webhooks, signed receipts or artifacts, password hashing, checksums, encryption at rest, key storage, and third-party providers. For each one, record the algorithms measured on the running system (probe it, don't read the config), the library and its version, whether CNSA 2.0 is supported today (yes or no, and why), the change needed, the rollback step, and who owns it.

## 2. Classify each component

Mark each one as: can move now; blocked by a library or upstream gap (name the version that would fix it); or blocked externally, by a certificate authority, a provider, or a protocol fixed by design. Rank the work by the transition dates in NSA's current CNSA 2.0 guidance, read at the source, since they are revised. Never claim compliance for a component you have not measured. Keep three levels apart in the report: algorithms aligned, protocol configured per its approved profile, and validated deployment (certified modules, policy sign-off). This skill gets you to the first two; the third needs the system owner's accreditation process.

## 3. Never downgrade

If a component already uses a hybrid post-quantum key exchange (for example sntrup761 or ML-KEM-768 hybrids), keep it first in the order. Replacing it with a classical-only CNSA 1.0 algorithm is a regression. These hybrids are not CNSA 2.0 algorithms: report them as quantum-resistant protection kept, separate from CNSA 2.0 status.

## 4. Stay compatible

Old signatures, receipts, checksums and stored ciphertext must still verify and decrypt. Where the protocol or format supports it, add the new algorithm alongside the old one (dual hash, dual signature); check that verifiers accept it before relying on it. Write new data with the new algorithm and keep a verify-only path for old data. Do not break clients that cannot negotiate the new algorithms yet, such as browsers. Test negotiation from each client type, check that certificate chains still validate, and confirm no client silently ends up on a weaker algorithm.

## 5. Every change ships as three pieces

First, the apply step: back up the original, make the change, reload. Second, a separate rollback step that restores the backup and reloads; test it before you apply. Third, a readback check that probes the live system and prints `CNSA_<COMPONENT>=MISS` before the change and `MET` after. It fails closed: MET only when every property it checks was observed on the live system; an error, timeout, unsupported probe or ambiguous result prints MISS. For remote access (SSH, VPN), keep the current session open, test a fresh, independently authenticated login, and set a timer that reverts automatically unless that login succeeds. Rollback restores configuration only: never restore old private keys or stateful signing state (LMS/XMSS), since reusing a one-time signing state breaks the scheme. Back up keys only through the key store's own export, never by printing or copying them.

## 6. Review and rollout

Stage every change on a non-production copy first. Before production: confirm the library versions and every dependent client are ready, schedule a maintenance window wherever service can be disrupted, and prove recovery, meaning the service works again after rollback, not only that the configuration was restored.

Make one logical change per review, read by someone other than the author. Roll out to a single component or host first, then the rest, and re-run the readback after each step. Report the true state: planned, tested, deployed, verified live.

## Deliver

The inventory table; the apply, rollback and readback scripts for each component that can move now; and a list of blockers, each with what would unblock it.
