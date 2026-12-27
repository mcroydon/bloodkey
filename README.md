# bloodkey

**A clean-room, MIT-licensed reimplementation of the [Valkey](https://valkey.io/) 8.x API surface in [Blood](https://github.com/anomalyco/blood).**

## Highlights

- **181 / 243 (74.5%) top-level Valkey 8.1 commands** (see [CONFORMANCE.md](CONFORMANCE.md)), including **100% parity** across **Connection**, **Strings** (incl. Valkey 8.1 `SET ... IFEQ` and `LCS IDX`), **Hashes** (incl. Valkey 8/9 per-field `HEXPIRE`/`HTTL`/`HPERSIST`), **Lists** (incl. `BLPOP`/`BRPOP`/`BLMOVE`/`BLMPOP`), **Sets**, **Sorted Sets** (32-level skip list + dict, incl. `BZPOPMIN`/`BZPOPMAX`/`BZMPOP`), **Bitmaps** (`BITFIELD`/`BITFIELD_RO`), **Pub/Sub** (native RESP3 push frames `>`), and **Transactions** (`MULTI`/`EXEC`/`DISCARD`/`WATCH`/`UNWATCH`).
- **RESP2 + RESP3 + Inline wire protocol** (`HELLO 2`/`3`, pipelining, binary-safe keys & values).
- **Single-threaded `std.sys.Poll` (kqueue/epoll) reactor** preserving Valkey's atomic single-threaded execution model, with graceful `SIGINT`/`SIGTERM` shutdown and `SIGHUP` live configuration reload.
- **Dual-mode Persistence (`pkg/persist`)**:
  - **Valkey-compatible RDB v11** (`valkey_compat = true`, `snapshot_format = "rdb"`, default) with standard Jones/Valkey CRC64 checksums, plus `SAVE`, `BGSAVE`, `LASTSAVE`, `DUMP`, and `RESTORE`.
  - **Native Fast `BKDB0001`** (`valkey_compat = false` / `--no-valkey-compat` or `snapshot_format = "bkdb"`): zero-varint little-endian binary snapshots with CRC64 integrity that also persist Valkey 8/9 per-field Hash TTLs losslessly.
  - **Append-Only File (AOF)**: `appendonly`, `appendfsync` (`always`/`everysec`/`no`), crash-safe replay, and atomic `BGREWRITEAOF`.
- **Memory Accounting & Eviction**: `maxmemory` and all 8 Valkey eviction policies (`noeviction`, `allkeys-lru`, `volatile-lru`, `allkeys-lfu`, `volatile-lfu`, `allkeys-random`, `volatile-random`, `volatile-ttl`).
- **Multi-format Configuration by Filename Extension**: `.toml` (default), `.yml`/`.yaml`, `.json`, and `.conf` (`valkey.conf` subset with `512mb`/`1gb` units), plus zero-config CLI flags.
- **Hardened RESP Parser**: `proto-max-bulk-len`, query buffer limits, RESP3 nesting depth limits, `i64` overflow & negative-count guards, constant-time `AUTH`, and immediate disconnect on cross-protocol HTTP `POST`/`Host:` smuggling.
- **Built-in Companion Tools**:
  - `bloodkey --tui`: live interactive terminal dashboard built on Blood's `pkg/tui` + `pkg/redis` (ops/sec sparkline, hit rate, connected clients, keyspace, and live `SLOWLOG`).
  - `bloodkey-cli`: RESP2/RESP3 CLI & REPL powered by Blood's first-party `pkg/redis`, plus `bloodkey-cli --bench` multi-client pipelined benchmark runner.

## Quick Start

```sh
blood check
blood test
blood build app/bloodkey --opt 3 --lto thin -o target/bloodkey
blood build app/bloodkey-cli --opt 3 --lto thin -o target/bloodkey-cli

# Zero-config server on 127.0.0.1:6379
./target/bloodkey

# Or pass any supported config format by extension (.toml, .yml, .yaml, .json, .conf)
./target/bloodkey --config examples/bloodkey.toml
./target/bloodkey --config examples/bloodkey.yaml
./target/bloodkey --config examples/bloodkey.json
./target/bloodkey --config examples/bloodkey.conf

# Persistence modes: Valkey-compatible RDB (default) vs native fast BKDB vs AOF
./target/bloodkey --dir ./data --snapshot-format rdb
./target/bloodkey --dir ./data --no-valkey-compat          # native BKDB0001
./target/bloodkey --dir ./data --appendonly

# Query with bloodkey-cli (or valkey-cli / redis-cli / valkey-py)
./target/bloodkey-cli SET greeting "hello bloodkey" EX 60
./target/bloodkey-cli GET greeting

# Live terminal dashboard & built-in benchmark
./target/bloodkey --tui --port 6379
./target/bloodkey-cli -p 6379 --bench --requests 100000 -c 50 -P 16
```

## Benchmarks

Measured locally on macOS Apple Silicon (`--opt 3 --lto thin`, `16B` values) using `bloodkey-cli --bench`:

| Command | `c=1, P=1` (ops/sec) | `c=1, P=1` P50 / P99 | `c=50, P=1` (ops/sec) | `c=50, P=1` P99 | `c=50, P=16` (ops/sec) | `c=50, P=16` P99 |
| :--- | ---: | :---: | ---: | :---: | ---: | :---: |
| `PING` | 49,504 | 0.01 / 0.06 ms | 150,602 | 0.93 ms | 1,470,588 | 2.46 ms |
| `SET` | 46,511 | 0.01 / 0.07 ms | 143,678 | 1.17 ms | 1,492,537 | 1.18 ms |
| `GET` | 43,478 | 0.01 / 0.07 ms | 163,398 | 0.95 ms | 1,515,151 | 1.21 ms |
| `INCR` | 44,642 | 0.01 / 0.07 ms | 181,159 | 0.76 ms | 1,428,571 | 1.59 ms |
| `HSET` | 42,918 | 0.01 / 0.08 ms | 193,050 | 0.67 ms | 1,234,567 | 1.34 ms |
| `LPUSH` | 45,662 | 0.01 / 0.08 ms | 191,570 | 0.68 ms | 1,408,450 | 1.30 ms |
| `ZADD` | 32,786 | 0.01 / 0.09 ms | 103,092 | 1.78 ms | 649,350 | 2.41 ms |

## Conformance & Security Testing

- **Blood unit & integration suite:** `blood test` (30 workspace test suites, `0` lint findings via `blood lint`).
- **Security & protocol probes:** `python3 tools/conformance/security_probe.py ./target/bloodkey` (20/20 probes: pipelining, 1-byte split-TCP framing, HTTP `POST`/`Host:` rejection, bulk/multibulk DoS bounds, `NOAUTH`/`WRONGPASS`, `i64` overflow guards).
- **`valkey-py` RESP2 & RESP3 suite (MIT):** `tools/conformance/valkey_py_suite.py` (28/28 suites covering all data types, Valkey 8/9 `HEXPIRE`, Pub/Sub, Transactions, Blocking ops, `SLOWLOG`/`MONITOR`, `DUMP`/`RESTORE`, `maxmemory` eviction, `SIGHUP` reload, RDB v11, native BKDB0001, and AOF + `BGREWRITEAOF`).
- **Upstream Valkey 8.1.0 Tcl suites (BSD-3-Clause, fetched out-of-tree):** `bash tools/conformance/run_valkey_tcl.sh ./target/bloodkey unit/bitfield unit/type/string unit/type/zset ...` (`unit/bitfield` 18/18, `unit/type/zset` 96/97 non-blocking, `unit/type/string` 83/85).

## License

MIT License — Copyright (c) 2026 Matt Croydon. See [LICENSE](LICENSE).
Upstream Valkey conformance tests and `src/commands/*.json` metadata remain under Valkey's BSD-3-Clause license and are fetched out-of-tree into gitignored `.cache/` by `tools/conformance/` rather than vendored into this repository.
