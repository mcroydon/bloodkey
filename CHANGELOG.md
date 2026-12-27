# Changelog

All notable changes to `bloodkey` are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] — 2026-12-27

Initial public release built and verified on **Blood `0.0.25`** under the **MIT License**.

### Added
- **`pkg/resp`**: Pure (`caps: []`) streaming RESP2 + RESP3 + inline wire parser and encoder with `proto-max-bulk-len`, multibulk, inline-length, and nesting-depth limits, plus immediate fatal disconnect on cross-protocol HTTP `POST` / `Host:` smuggling attempts.
- **`pkg/config`**: Multi-format configuration loader auto-dispatched by filename extension (`.toml` default, `.yml`/`.yaml`, `.json`, and `.conf` `valkey.conf` subset with byte-size suffixes) plus CLI overrides and zero-config defaults.
- **`pkg/store` & `pkg/dispatch`**: Multi-DB binary-safe in-memory store with passive + active millisecond TTL expiration, Valkey glob matcher, constant-time `AUTH`, `HELLO 2/3` negotiation, and 58 top-level Valkey 8.1 commands across Connection (100%), Strings (95%, including Valkey 8.1 `SET ... IFEQ`), Keys/Expiry (72%), and Server/Introspection.
- **`pkg/server`, `app/bloodkey`, & `app/bloodkey-cli`**: Single-threaded `std.sys.Poll` (kqueue/epoll) non-blocking server with full command pipelining, plus `bloodkey-cli` (one-shot & interactive REPL) built directly on Blood's official `pkg/redis`.
- **Conformance & CI**: Out-of-tree Valkey 8.1.0 BSD-3 Tcl conformance runner (`tools/conformance/run_valkey_tcl.sh`), `src/commands/*.json` parity report generator (`CONFORMANCE.md`), 20-probe RESP/CVE security suite (`tools/conformance/security_probe.py`), and GitHub Actions CI, Release, and Blood toolchain-bump workflows.
