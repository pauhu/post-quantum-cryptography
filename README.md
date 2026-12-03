# Pauhu Post-Quantum Cryptography

Proposed: post-quantum key encapsulation and signatures through an open library. Nothing here is a finished cryptographic product; read the status in AGENTS.md before use.

**Reading this repository is free. Listing the backend's tools works without a key; getting answers needs a free Pauhu developer key.** Get a free Pauhu developer key by signing in with GitHub at https://api.pauhu.dev/v1/dev/github/start (terms: https://pauhu.dev/developer-terms/) (valid 90 days, 50 requests a day reset 00:00 UTC, at most 5 a minute). Requests go to the Pauhu demo backend; without a key you can list tools but get no answers.

- AI assistants: read [AGENTS.md](AGENTS.md).
- MCP clients: [server.json](server.json) (remote, header `Authorization: Bearer <key>`).

Status: proposed. Licence: Apache-2.0.

Copyright © 2026 Pauhu Ltd. Written and maintained by Pauhu Ltd.

## Quickstart

1. Get a free Pauhu developer key by signing in with GitHub at https://api.pauhu.dev/v1/dev/github/start (terms: https://pauhu.dev/developer-terms/)
2. Set it in your own shell without typing it into the command line: `read -rs PAUHU_DEV_KEY && export PAUHU_DEV_KEY` (never commit it, never paste it into a script or a shared log).
   The quickstart accepts only the developer key format `pdev_` followed by 32 to 256 letters, digits, `-` or `_`; anything else stops with exit code 2. The output is valid JSON or nothing: if a reply contains your key, the quickstart prints "reply contained your key; not shown" and exits with code 1.
3. Run one of `bash examples/quickstart.sh` (needs curl and python3), `node examples/quickstart.mjs` or `python3 examples/quickstart.py`. Each lists the tools the backend offers. Without a key they still list tools and say answers need one; with a key they send it as a bearer header. Each checks the reply strictly and stops with a short message on any problem.
4. Connect your AI coding tool with [examples/mcp-config.json](examples/mcp-config.json) or [server.json](server.json).

Tests: `python3 -m pytest tests` runs all three examples against a local fake server; nothing leaves your machine.

## What It Does

For developers preparing AI applications and devices for post-quantum cryptography. It focuses on key encapsulation and digital signatures. Users can ask about cryptographic standards and implementation requirements. An implementation based on an open cryptographic library is proposed.

## Backend Tools It Uses

- `ask`: Cryptography and standards questions.
- `pauhu_search`: Search reference material.
- `fetch`: Retrieve source material.

## Skill: CNSA 2.0 migration

[skills/cnsa2-migration/SKILL.md](skills/cnsa2-migration/SKILL.md) is an agent skill (Apache-2.0) for moving a system's cryptography to the NSA CNSA 2.0 suite one component at a time: inventory first, a tested rollback for every change, and a live readback before anything is called done. It covers TLS, SSH, VPN, code signing, hashing and encryption at rest. Copy the folder into your assistant's skills directory, or point your assistant at the file.

## Example

What is the difference between ML-KEM and ML-DSA, and when should each be used?

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "ask",
    "arguments": {
      "question": "What is the difference between ML-KEM and ML-DSA, and when should each be used?"
    }
  }
}
```

Arguments are illustrative; run quickstart to see each tool's schema.

## Limits

- Free developer key: 50 requests a day.
- Cryptographic implementation is proposed.
- The migration skill is guidance; it changes nothing on your systems by itself.
- Does not generate or manage cryptographic keys.
- Does not encrypt or sign data.
- Does not certify cryptographic implementations.

## The Pauhu Menu

This repository is one item on [the Pauhu Menu](https://github.com/pauhu), which lists every Pauhu repository and the developer key terms in one place.

## Build Your Own Expansion Pack

Fork this base pack and add your own tools; see [EXTENDING.md](EXTENDING.md). Keep the LICENSE and NOTICE files.
