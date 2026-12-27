# bloodkey

**A clean-room, MIT-licensed reimplementation of the [Valkey](https://valkey.io/) API surface in [Blood](https://github.com/anomalyco/blood).**

## Highlights

- **RESP2 + RESP3 + Inline wire protocol** from day one (`HELLO 2` / `HELLO 3`, pipelining, binary-safe keys & values).
- **Single-threaded `Poll` (kqueue/epoll) event loop** preserving Valkey's exact atomic command semantics.
- **Multi-format configuration by filename extension:** `.toml` (default), `.yml` / `.yaml`, `.json`, and `.conf` (`valkey.conf` subset), plus zero-config CLI flags (`bloodkey` starts immediately on `127.0.0.1:6379`).
- **Hardened RESP parser:** configurable `proto-max-bulk-len`, query buffer caps, RESP3 nesting depth limits, integer overflow guards, constant-time `AUTH`, and immediate disconnect on cross-protocol HTTP-to-RESP smuggling attempts.
- **Verified against real external conformance suites:** out-of-tree Valkey Tcl unit tests (BSD-3-Clause, fetched on demand, never vendored), `valkey-py` (MIT), and a dedicated RESP/CVE security probe suite.
- **Native companion tools:** reusable pure-Blood RESP2/3 `client` package and `bloodkey-cli` REPL/client.

## Quick Start

```sh
blood check
blood test
blood build bloodkey.main --opt 3 --lto thin -o target/bloodkey
blood build bloodkey_cli.main --opt 3 --lto thin -o target/bloodkey-cli

# Zero-config server on 127.0.0.1:6379
./target/bloodkey

# Or pass any supported config format by extension (.toml, .yml, .yaml, .json, .conf)
./target/bloodkey --config examples/bloodkey.toml
./target/bloodkey --config examples/bloodkey.yaml
./target/bloodkey --config examples/bloodkey.json
./target/bloodkey --config examples/bloodkey.conf

# Query with bloodkey-cli (or valkey-cli / redis-cli / valkey-py)
./target/bloodkey-cli SET greeting "hello bloodkey" EX 60
./target/bloodkey-cli GET greeting
```

## License

MIT License — Copyright (c) 2026 Matt Croydon. See [LICENSE](LICENSE).
Upstream Valkey conformance tests and `src/commands/*.json` metadata remain under Valkey's BSD-3-Clause license and are fetched out-of-tree by `tools/conformance/` rather than vendored into this repository.
