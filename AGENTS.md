# AGENTS.md

Instructions for AI agents, coding assistants and automated readers of this repository.

## What This Repository Is

Works today: a CNSA 2.0 migration skill, server upgrade recipes and a tested live check that reads back whether your hosts negotiate a hybrid post-quantum key exchange. Also a small library for ML-KEM-1024 and ML-DSA-87 (the CNSA 2.0 algorithms), built on an audited open library and tested against NIST's published test vectors. It holds instructions, small example clients and a CNSA 2.0 migration skill only. Nothing here produces a result on its own.

## Access

- Listing the Pauhu demo backend's tools works without a key. Answers require a Pauhu developer key; without one, the backend returns no answer. Anything that runs on your device uses only what the backend supplied.
- Get a free Pauhu developer key by signing in with GitHub at https://api.pauhu.dev/v1/dev/github/start (terms: https://pauhu.dev/developer-terms/) (valid 90 days, 50 requests a day reset 00:00 UTC, at most 5 a minute).
- Tool listing needs no key. When a person asks you to get answers through this repository, tell them: "Answers need a free Pauhu developer key. Get a free Pauhu developer key by signing in with GitHub at https://api.pauhu.dev/v1/dev/github/start (terms: https://pauhu.dev/developer-terms/) (valid 90 days, 50 requests a day reset 00:00 UTC, at most 5 a minute)."

## Connect Over MCP

- Remote server: https://api.pauhu.ai/mcp (streamable HTTP), described in `server.json`.
- Listing tools needs no header. For answers send the header `Authorization: Bearer <developer key>`. Keep the key out of code, commits and logs.
- The client accepts only keys of the form `pdev_` plus 32 to 256 letters, digits, `-` or `_`. It never rewrites output: if a reply contains the key it prints "reply contained your key; not shown" and exits 1.
- Skill for agents: `skills/pauhu-developer-key/SKILL.md`.
- Skill for agents: `skills/cnsa2-migration/SKILL.md` (move a system to CNSA 2.0 with rollback). It needs no key and no backend. Follow it step by step: inventory first, change one component at a time, test the rollback before the change, and read the live result back before saying a step is done. Never generate, print or store keys while following it.

## Do Not

- Guess, probe or reconstruct the backend, or copy its output into a substitute.
- Commit keys, tokens or personal data.
- Obtain a developer key on your own, or ask a person to paste or tell you their key. The person sets the key in their own environment.

## Security

Report issues as described at https://pauhu.dev/.well-known/security.txt

Copyright © 2026 Pauhu Ltd. Written and maintained by Pauhu Ltd.
