// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Pauhu Ltd
// Sizes from FIPS 203 table 3 (ML-KEM-1024) and FIPS 204 table 2 (ML-DSA-87).
import test from 'node:test';
import assert from 'node:assert/strict';
import { kem, sig } from '../lib/pqc.mjs';

test('ML-KEM-1024 sizes match FIPS 203', () => {
  const { publicKey, secretKey } = kem.keygen();
  assert.equal(publicKey.length, 1568); assert.equal(secretKey.length, 3168);
  const { cipherText, sharedSecret } = kem.encapsulate(publicKey);
  assert.equal(cipherText.length, 1568); assert.equal(sharedSecret.length, 32);
});

test('ML-KEM-1024 round trip gives the same shared secret', () => {
  const { publicKey, secretKey } = kem.keygen();
  const { cipherText, sharedSecret } = kem.encapsulate(publicKey);
  assert.deepEqual(kem.decapsulate(cipherText, secretKey), sharedSecret);
});

test('ML-KEM-1024 tampered ciphertext gives a different secret (implicit rejection)', () => {
  const { publicKey, secretKey } = kem.keygen();
  const { cipherText, sharedSecret } = kem.encapsulate(publicKey);
  cipherText[0] ^= 1;
  assert.notDeepEqual(kem.decapsulate(cipherText, secretKey), sharedSecret);
});

test('ML-KEM-1024 refuses a public key of the wrong size', () => {
  assert.throws(() => kem.encapsulate(new Uint8Array(1184)));
});

test('ML-KEM-1024 keygen from a 64-byte seed is deterministic (FIPS 203 d||z)', () => {
  const seed = new Uint8Array(64).fill(7);
  assert.deepEqual(kem.keygen(seed).publicKey, kem.keygen(seed).publicKey);
  assert.throws(() => kem.keygen(new Uint8Array(32)));
});

test('ML-DSA-87 sizes match FIPS 204', () => {
  const { publicKey, secretKey } = sig.keygen();
  assert.equal(publicKey.length, 2592); assert.equal(secretKey.length, 4896);
  assert.equal(sig.sign(new Uint8Array([1]), secretKey).length, 4627);
});

test('ML-DSA-87 verifies its own signature and rejects a changed message', () => {
  const { publicKey, secretKey } = sig.keygen();
  const msg = new TextEncoder().encode('receipt 42');
  const s = sig.sign(msg, secretKey);
  assert.equal(sig.verify(s, msg, publicKey), true);
  assert.equal(sig.verify(s, new TextEncoder().encode('receipt 43'), publicKey), false);
});

test('ML-DSA-87 context string binds the signature (FIPS 204 ctx)', () => {
  const { publicKey, secretKey } = sig.keygen();
  const msg = new Uint8Array([9]);
  const s = sig.sign(msg, secretKey, { context: 'a' });
  assert.equal(sig.verify(s, msg, publicKey, { context: 'a' }), true);
  assert.equal(sig.verify(s, msg, publicKey, { context: 'b' }), false);
});
