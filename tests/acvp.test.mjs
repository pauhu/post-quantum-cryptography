// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Pauhu Ltd
// Known-answer tests from NIST ACVP (see tests/vectors/acvp-cnsa2.json for source and sha256).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { ml_kem1024 } from '@noble/post-quantum/ml-kem.js';
import { kem, sig } from '../lib/pqc.mjs';

const V = JSON.parse(readFileSync(new URL('./vectors/acvp-cnsa2.json', import.meta.url)));
const hex = (s) => Uint8Array.from(Buffer.from(s, 'hex'));
const eq = (a, b) => Buffer.from(a).equals(Buffer.from(b));

test('vectors loaded', () => {
  assert.ok(V.kemKeyGen.length && V.kemEncap.length && V.kemDecap.length && V.dsaSigVer.length);
});
for (const t of V.kemKeyGen) test(`ML-KEM-1024 keyGen tc${t.tcId}`, () => {
  const { publicKey, secretKey } = kem.keygen(Uint8Array.from([...hex(t.d), ...hex(t.z)]));
  assert.ok(eq(publicKey, hex(t.ek)) && eq(secretKey, hex(t.dk)));
});
// Encapsulation with a fixed m is not part of the wrapper API, so this checks the pinned upstream directly.
for (const t of V.kemEncap) test(`ML-KEM-1024 encap (upstream) tc${t.tcId}`, () => {
  const { cipherText, sharedSecret } = ml_kem1024.encapsulate(hex(t.ek), hex(t.m));
  assert.ok(eq(cipherText, hex(t.c)) && eq(sharedSecret, hex(t.k)));
});
for (const t of V.kemDecap) test(`ML-KEM-1024 decap tc${t.tcId}`, () => {
  assert.ok(eq(kem.decapsulate(hex(t.c), hex(t.dk)), hex(t.k)));
});
for (const t of V.dsaSigVer) test(`ML-DSA-87 sigVer tc${t.tcId} expect ${t.testPassed}`, () => {
  assert.equal(sig.verify(hex(t.signature), hex(t.message), hex(t.pk), { context: hex(t.context) }), t.testPassed);
});
