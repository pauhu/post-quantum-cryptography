// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Pauhu Ltd
// CNSA 2.0 algorithms over @noble/post-quantum (MIT, audited):
//   kem = ML-KEM-1024 (FIPS 203), sig = ML-DSA-87 (FIPS 204).
// This file adds size checks and a small fixed API. It does no cryptography itself.
import { ml_kem1024 } from '@noble/post-quantum/ml-kem.js';
import { ml_dsa87 } from '@noble/post-quantum/ml-dsa.js';

const SIZES = Object.freeze({
  kem: { publicKey: 1568, secretKey: 3168, cipherText: 1568, sharedSecret: 32, seed: 64 },
  sig: { publicKey: 2592, secretKey: 4896, signature: 4627, seed: 32 },
});

function need(name, v, len) {
  if (!(v instanceof Uint8Array) || v.length !== len) throw new TypeError(`${name} must be ${len} bytes`);
}
function ctx(opts) {
  const c = opts && opts.context;
  if (c === undefined) return {};
  const b = typeof c === 'string' ? new TextEncoder().encode(c) : c;
  if (!(b instanceof Uint8Array) || b.length > 255) throw new TypeError('context must be at most 255 bytes');
  return { context: b };
}

export const kem = Object.freeze({
  name: 'ML-KEM-1024', sizes: SIZES.kem,
  keygen(seed) { if (seed !== undefined) need('seed', seed, 64); return ml_kem1024.keygen(seed); },
  encapsulate(publicKey) { need('publicKey', publicKey, 1568); return ml_kem1024.encapsulate(publicKey); },
  decapsulate(cipherText, secretKey) {
    need('cipherText', cipherText, 1568); need('secretKey', secretKey, 3168);
    return ml_kem1024.decapsulate(cipherText, secretKey);
  },
});

export const sig = Object.freeze({
  name: 'ML-DSA-87', sizes: SIZES.sig,
  keygen(seed) { if (seed !== undefined) need('seed', seed, 32); return ml_dsa87.keygen(seed); },
  sign(message, secretKey, opts) {
    need('secretKey', secretKey, 4896);
    return ml_dsa87.sign(message, secretKey, ctx(opts));
  },
  verify(signature, message, publicKey, opts) {
    if (!(signature instanceof Uint8Array) || signature.length !== 4627) return false;
    if (!(publicKey instanceof Uint8Array) || publicKey.length !== 2592) return false;
    try { return ml_dsa87.verify(signature, message, publicKey, ctx(opts)); } catch { return false; }
  },
});
