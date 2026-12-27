# Changelog

All notable changes to `bloodkey` are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Initial `bloodkey` workspace pinned to Blood `0.0.24` under MIT license.
- `pkg/resp`: Streaming RESP2 + RESP3 + inline parser & encoder with security limits and cross-protocol HTTP rejection.
- `pkg/config`: Multi-format configuration loader dispatched by extension (`.toml`, `.yml`/`.yaml`, `.json`, `.conf`) plus zero-config CLI overrides.
- `pkg/store` & `pkg/dispatch`: Multi-DB in-memory store with passive + active ms TTL expiration, core Connection/Server/Introspection, Strings, and Keys commands.
- `pkg/server`: Single-threaded `Poll` (kqueue/epoll) non-blocking TCP server with pipelining.
- `pkg/client` & `app/bloodkey-cli`: Reusable pure-Blood RESP2/3 client library and interactive CLI.
- Out-of-tree Valkey Tcl conformance runner, command parity checker, and RESP security/CVE probe suite.
