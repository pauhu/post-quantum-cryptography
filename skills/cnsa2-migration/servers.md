# Server recipes: hybrid post-quantum key exchange today

These steps turn on a hybrid post-quantum key exchange for TLS and SSH. Hybrid means a classical exchange and ML-KEM together: if either one holds, the session key holds. This protects recorded traffic against a future quantum computer ("harvest now, decrypt later").

**Status:** an ML-KEM-768 hybrid is quantum-resistant protection, not CNSA 2.0. CNSA 2.0 key establishment is ML-KEM-1024. Report the two separately, as SKILL.md section 3 says.

Each recipe follows SKILL.md section 5: back up, apply, reload, then read back the live system. Keep the rollback step ready before you apply.

## Read back first and last

```sh
tools/pq_tls_check.sh example.org api.example.org:8443
```

The check needs OpenSSL 3.5 or newer on the machine running it (a probe that is too old prints `MISS reason=probe_unsupported`). It prints `PQ_TLS=MISS` before the change and `PQ_TLS=MET` after. MET means one thing: the probe completed and the server chose one of the offered hybrid groups. It does not check the certificate; check that separately. For SSH:

```sh
ssh -vv -o BatchMode=yes user@host true 2>&1 | grep -m1 'kex: algorithm'
```

The change is done when this prints `mlkem768x25519-sha256` or `sntrup761x25519-sha512`.

## Caddy

Caddy 2.10 and newer offers `X25519MLKEM768` by default. Upgrade the binary; no config change is needed. If your Caddyfile pins `curves`, add `x25519mlkem768` first:

```
tls {
    curves x25519mlkem768 x25519 secp256r1
}
```

Rollback: restore the previous binary or Caddyfile, then `caddy reload`.

## nginx

nginx must be linked against OpenSSL 3.5 or newer (`nginx -V` shows the version). Then:

```
ssl_protocols TLSv1.2 TLSv1.3;
ssl_ecdh_curve X25519MLKEM768:X25519:prime256v1:secp384r1;
```

Test the config, then reload: `nginx -t && nginx -s reload`. Rollback: restore the `.bak`, then run `nginx -t && nginx -s reload`.

## Apache httpd

Apache httpd needs mod_ssl on OpenSSL 3.5 or newer.

```
SSLProtocol -all +TLSv1.2 +TLSv1.3
SSLOpenSSLConfCmd Groups X25519MLKEM768:X25519:prime256v1:secp384r1
```

Test the config, then reload: `apachectl configtest && apachectl graceful`. Rollback: restore the `.bak`, then reload the same way.

## HAProxy and other OpenSSL-based proxies

Set the TLS groups to the same list as above. In HAProxy that is `curves X25519MLKEM768:X25519:prime256v1` on the `bind` line or in `ssl-default-bind-curves`. The proxy must run on OpenSSL 3.5 or newer.

## CDN or managed load balancer

Many CDNs already offer the hybrid to browsers. Read it back with the check above rather than trusting the dashboard. Traffic from the CDN to your origin is a separate hop: run the check against the origin as well.

## OpenSSH

OpenSSH 9.0 and newer use `sntrup761x25519-sha512` by default, and 10.0 and newer use `mlkem768x25519-sha256` by default. Upgrade first. If an old `KexAlgorithms` line pins classical-only algorithms, list only what your build supports. `ssh -Q kex`, run on the server host, prints that list:

```
# OpenSSH 10.0 and newer
KexAlgorithms mlkem768x25519-sha256,sntrup761x25519-sha512,curve25519-sha256
# OpenSSH 9.0 to 9.9
KexAlgorithms sntrup761x25519-sha512,curve25519-sha256
```

Run `sshd -t` before every reload; if it fails, do not reload. Keep the current session open and test a fresh login from a second terminal before closing it (SKILL.md section 5). Rollback: restore `sshd_config.bak`, run `sshd -t`, then reload sshd.

## Clients and apps

- **Browsers:** current Chrome, Edge and Firefox offer `X25519MLKEM768`. Older clients keep using `X25519`, so nothing breaks for them.
- **Go:** 1.24 and newer offer it by default in `crypto/tls`.
- **OpenSSL-based apps (Python, Node, curl):** they get it once the OpenSSL they link is 3.5 or newer, and only if the app does not pin its groups.

Never remove the classical fallback groups while old clients still connect. The readback shows what each client actually negotiated.

## Beyond transport

TLS and SSH are the quick win. Signatures, tokens, stored ciphertext and firmware signing follow the inventory in SKILL.md, step by step.
