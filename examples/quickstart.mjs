// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Pauhu Ltd
// Pauhu connection quickstart (Node 18+). Lists the tools the Pauhu demo backend offers; listing works without a key.
// Answers need a free Pauhu developer key in PAUHU_DEV_KEY; if it is set it is sent as a bearer header.
const ENDPOINT = 'https://api.pauhu.ai/mcp';
const PROTOCOL = '2025-06-18';
const MAX_REPLY = 8 * 1024 * 1024;
const DEADLINE_MS = 120000;
const KEY_RE = /^pdev_[A-Za-z0-9_-]{32,256}$/;  // prefix and alphabet as the backend accepts them; the 32 minimum is this client's own
const SUPPORTED = ['2025-06-18', '2025-03-26', '2024-11-05'];
const SID_RE = /^[\x21-\x7e]{1,256}$/;
const KEY_HELP = 'Answers need a free Pauhu developer key: sign in with GitHub at https://api.pauhu.dev/v1/dev/github/start (terms: https://pauhu.dev/developer-terms/). Set it in your own shell as PAUHU_DEV_KEY.';
const key = process.env.PAUHU_DEV_KEY || '';
const LEAK = 'reply contained your key; not shown';
const fail = (m, code = 1) => { const t = 'error: ' + m; console.error(key && t.includes(key) ? LEAK : t); process.exit(code); };
if (key && !KEY_RE.test(key)) { console.error('error: PAUHU_DEV_KEY is not a Pauhu developer key (pdev_ then 32 or more letters, digits, - or _). ' + KEY_HELP); process.exit(2); }  // fixed text, never echoes the rejected value
const U = process.env.PAUHU_MCP_URL || ENDPOINT;
if (U !== ENDPOINT && !/^http:\/\/localhost:\d+\//.test(U)) fail('PAUHU_MCP_URL may only point at http://localhost:<port>/ (for tests)', 2);
if (!key) console.error('note: no PAUHU_DEV_KEY set; listing tools only. ' + KEY_HELP);

const post = async (body, sid, proto) => {
  const h = { 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream' };
  if (key) h.Authorization = 'Bearer ' + key;
  if (sid) h['Mcp-Session-Id'] = sid;
  if (proto) h['MCP-Protocol-Version'] = proto;
  let r, raw;
  try {
    r = await fetch(U, { method: 'POST', headers: h, body: JSON.stringify(body), redirect: 'manual', signal: AbortSignal.timeout(DEADLINE_MS) });
    if (r.status >= 300 && r.status < 400) fail('the server tried to redirect; refused so the key goes to one place only');
    if (!r.ok) fail('HTTP ' + r.status);  // the error body is untrusted and not shown
    const chunks = []; let n = 0;
    for await (const c of r.body ?? []) { n += c.length; if (n > MAX_REPLY) fail('the server reply is too large'); chunks.push(c); }
    raw = Buffer.concat(chunks);
  } catch (e) {
    fail(e && e.name === 'TimeoutError' ? 'the server reply took too long' : 'cannot reach the server or the reply broke off');
  }
  if (body.id === undefined && (r.status !== 202 || raw.length)) fail('the server did not answer the notification with an empty 202');
  let text;
  try { text = new TextDecoder('utf-8', { fatal: true }).decode(raw); } catch { fail('the server reply is not UTF-8'); }
  return { sid: r.headers.get('mcp-session-id'), ctype: r.headers.get('content-type') || '', text };
};

const LONE = /[\ud800-\udbff](?![\udc00-\udfff])|(?<![\ud800-\udbff])[\udc00-\udfff]/;
const check = (x) => {
  if (typeof x === 'string') { if (LONE.test(x)) throw new Error('lone surrogate'); }
  else if (Array.isArray(x)) x.forEach(check);
  else if (x && typeof x === 'object') for (const [k, v] of Object.entries(x)) { check(k); check(v); }
  return x;
};

// Strict JSON: no duplicate members, no NaN or Infinity, bounded depth. JSON.parse alone accepts duplicate members.
const NUM = /(?:-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?|true|false|null)/y;
const STR = /"(?:[^"\\\u0000-\u001f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"/y;
const strictParse = (text) => {
  let i = 0;
  const ws = () => { while (' \t\n\r'.includes(text[i]) && i < text.length) i++; };
  const val = (d) => {
    if (d > 200) throw new Error('too deep');
    ws();
    const c = text[i];
    if (c === '{') {
      i++; const o = {}; const seen = new Set(); ws();
      if (text[i] === '}') { i++; return o; }
      for (;;) {
        ws(); if (text[i] !== '"') throw new Error('key');
        const k = str(); if (seen.has(k)) throw new Error('duplicate member'); seen.add(k);
        ws(); if (text[i++] !== ':') throw new Error('colon');
        Object.defineProperty(o, k, { value: val(d + 1), enumerable: true, writable: true, configurable: true });
        ws(); const n = text[i++]; if (n === '}') return o; if (n !== ',') throw new Error('comma');
      }
    }
    if (c === '[') {
      i++; const a = []; ws();
      if (text[i] === ']') { i++; return a; }
      for (;;) { a.push(val(d + 1)); ws(); const n = text[i++]; if (n === ']') return a; if (n !== ',') throw new Error('comma'); }
    }
    if (c === '"') return str();
    NUM.lastIndex = i; const m = NUM.exec(text);
    if (!m) throw new Error('token');
    i += m[0].length;
    const v = JSON.parse(m[0]); if (typeof v === 'number' && !Number.isFinite(v)) throw new Error('overflow');
    return v;
  };
  const str = () => {
    STR.lastIndex = i; const m = STR.exec(text);
    if (!m) throw new Error('string');
    i += m[0].length; return JSON.parse(m[0]);
  };
  const v = val(0); ws(); if (i !== text.length) throw new Error('trailing');
  return v;
};

const parse = (text, ctype, wantId) => {
  let msgs;
  if (ctype.split(';')[0].trim().toLowerCase() === 'text/event-stream') {
    const t = text.replace(/\r\n?/g, '\n');
    if (!t.endsWith('\n\n')) fail('incomplete event stream');
    msgs = t.split('\n\n').map(ev => ev.split('\n').filter(l => l.startsWith('data:')).map(l => l.slice(5).replace(/^ /, '')).join('\n'));
  } else msgs = [text];
  const found = [];
  try {
    for (const m of msgs.filter(x => x.trim())) {
      const msg = strictParse(m);
      for (const x of Array.isArray(msg) ? msg : [msg]) {
        if (!x || typeof x !== 'object' || Array.isArray(x) || x.jsonrpc !== '2.0') fail('the server sent a message that is not JSON-RPC 2.0');
        if (!('method' in x) && Number.isInteger(x.id) && x.id === wantId) found.push(check(x));
      }
    }
  } catch { fail('unreadable reply'); }
  if (found.length !== 1) fail('the server sent no single reply for this request');
  const f = found[0];
  if (('error' in f) === ('result' in f)) fail('the server reply must hold exactly one of result and error');
  if ('error' in f) { const c = f.error && f.error.code; fail('server returned an error' + (Number.isInteger(c) && Math.abs(c) < 1e9 ? ' (code ' + c + ')' : '')); }  // server error text is never shown
  if (!f.result || typeof f.result !== 'object' || Array.isArray(f.result)) fail('the server result is not an object');
  return f.result;
};

const i = await post({ jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: PROTOCOL, capabilities: {}, clientInfo: { name: 'pauhu-quickstart', version: '0.1.0' } } });
const proto = parse(i.text, i.ctype, 1).protocolVersion;
if (!SUPPORTED.includes(proto)) fail('the server negotiated a protocol version this client does not support');
if (i.sid !== null && !SID_RE.test(i.sid)) fail('the server sent an unusable session id');
await post({ jsonrpc: '2.0', method: 'notifications/initialized' }, i.sid || undefined, proto);
const t = await post({ jsonrpc: '2.0', id: 2, method: 'tools/list' }, i.sid || undefined, proto);
const tools = parse(t.text, t.ctype, 2).tools;
if (!Array.isArray(tools) || !tools.every(x => x && typeof x === 'object' && typeof x.name === 'string' && x.name)) fail('the tool list has an unexpected shape');
const outText = JSON.stringify(tools, null, 2);
if (key && outText.includes(key)) { console.error(LEAK); process.exit(1); }
console.log(outText);
