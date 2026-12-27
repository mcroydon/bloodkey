# bloodkey

**A clean-room, MIT-licensed reimplementation of the [Valkey](https://valkey.io/) 8.x API surface in [Blood](https://github.com/anomalyco/blood).**

## Highlights

- **215 / 243 (88.5%) top-level Valkey 8.1 commands** (see [CONFORMANCE.md](CONFORMANCE.md)), including **100% parity across 11 command groups**: **Connection**, **Strings** (incl. Valkey 8.1 `SET ... IFEQ` and `LCS IDX`), **Hashes** (incl. Valkey 8/9 per-field `HEXPIRE`/`HTTL`/`HPERSIST`), **Lists** (incl. `BLPOP`/`BRPOP`/`BLMOVE`/`BLMPOP`), **Sets**, **Sorted Sets** (32-level skip list + dict, incl. `BZPOPMIN`/`BZPOPMAX`/`BZMPOP`), **Bitmaps** (`BITFIELD`/`BITFIELD_RO`), **Geospatial** (`GEOADD`/`GEODIST`/`GEOHASH`/`GEOSEARCH*`), **Streams & Consumer Groups** (`XADD`/`XRANGE`/`XREAD BLOCK`/`XGROUP`/`XREADGROUP`/`XACK`/`XPENDING`/`XCLAIM`/`XAUTOCLAIM`/`XINFO`), **Pub/Sub** (native RESP3 push frames `>`), and **Transactions** (`MULTI`/`EXEC`/`DISCARD`/`WATCH`/`UNWATCH`), plus **HyperLogLog** (`PFADD`/`PFCOUNT`/`PFMERGE`), **ACL v2** (`ACL SETUSER/LIST/GETUSER/DRYRUN/LOG/GENPASS`), and **Sandboxed Lua 5.1 Scripting** (`EVAL`/`EVAL_RO`/`EVALSHA`/`SCRIPT` via Blood's first-party `lua` package).
- **RESP2 + RESP3 + Inline wire protocol** (`HELLO 2`/`3`, pipelining, binary-safe keys & values).
- **Single-threaded & Multi-core Sharded `std.sys.Poll` (kqueue/epoll) reactors**: lock-free single-threaded Valkey-exact execution by default (`--shards 1`), plus opt-in multi-core sharded mode (`--shards N` / `--shards auto`, 64 lock-striped buckets, pipeline lock-coalescing, lock-free `PING`), graceful `SIGINT`/`SIGTERM` shutdown, and `SIGHUP` live configuration reload.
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

# Zero-config server on 127.0.0.1:6379 (single-core default) or multi-core sharded
./target/bloodkey
./target/bloodkey --shards auto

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

Head-to-head single-core comparison against **Valkey 8.1.0** (`-O3 -flto`, `malloc=libc`, `--save "" --appendonly no`) using upstream `valkey-benchmark` on macOS Apple Silicon M2 (`bloodkey v0.4.2`, `--opt 3 --lto thin`, 16B values, median of 3 runs):

### Deep Pipeline (`-c 50 -P 64 -n 500000 -d 16`)

| Command | Valkey 8.1.0 (ops/sec) | `bloodkey 0.4.2` (ops/sec) | Speedup | Valkey P99 | `bloodkey` P99 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `INCR` | 2,512,724 | **6,173,234** | **2.46x** | 1.383 ms | **0.887 ms** |
| `SET` | 1,742,272 | **6,024,482** | **3.46x** | 1.959 ms | **0.423 ms** |
| `GET` | 2,475,406 | **5,952,762** | **2.40x** | 1.431 ms | **0.359 ms** |
| `LPUSH` | 1,683,610 | **5,618,337** | **3.34x** | 2.039 ms | **0.983 ms** |
| `PING_INLINE` | 2,222,364 | **5,208,666** | **2.34x** | 1.775 ms | **0.599 ms** |
| `ZADD` | 1,524,488 | **4,545,746** | **2.98x** | 2.239 ms | **0.887 ms** |
| `HSET` | 1,724,248 | **4,237,560** | **2.46x** | 1.991 ms | **0.903 ms** |

### Standard Pipeline (`-c 50 -P 16 -n 300000 -d 16`) & 100k Random Keyspace (`-r 100000`)

| Workload / Command | Valkey 8.1.0 (ops/sec) | `bloodkey 0.4.2` (ops/sec) | Speedup | Valkey P99 | `bloodkey` P99 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `P=16` `ZADD` | 1,149,425 | **2,521,008** | **2.19x** | 0.847 ms | **0.231 ms** |
| `P=16` `HSET` | 1,276,596 | **2,500,000** | **1.96x** | 0.735 ms | **0.271 ms** |
| `P=16` `INCR` | 1,714,286 | **2,459,016** | **1.43x** | 0.559 ms | **0.231 ms** |
| `P=16` `LPUSH` | 1,234,568 | **2,439,024** | **1.98x** | 0.791 ms | **0.223 ms** |
| `P=16` `SET` | 1,351,351 | **2,290,076** | **1.69x** | 0.671 ms | **0.279 ms** |
| `P=16` `GET` | 1,744,186 | **2,290,076** | **1.31x** | 0.543 ms | **0.231 ms** |
| `P=16` `PING_INLINE` | 1,685,393 | **2,290,076** | **1.36x** | 0.551 ms | **0.239 ms** |
| `P=16, r=100k` `HSET` | 1,020,408 | **1,973,684** | **1.93x** | 1.095 ms | **0.671 ms** |
| `P=16, r=100k` `SET` | 1,090,909 | **1,886,792** | **1.73x** | 0.919 ms | **0.719 ms** |
| `P=16, r=100k` `GET` | 1,449,275 | **1,744,186** | **1.20x** | 0.727 ms | 0.791 ms |
| `P=16, r=100k` `INCR` | 1,265,823 | **1,578,947** | **1.25x** | 0.863 ms | **0.839 ms** |

### Single-Client Latency (`-c 1 -P 1 -n 25000 -d 16`)

| Command | Valkey 8.1.0 (ops/sec) | `bloodkey 0.4.2` (ops/sec) | Speedup | Valkey P99 | `bloodkey` P99 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `SET` | 44,803 | **48,170** | **1.08x** | 0.031 ms | **0.023 ms** |
| `HSET` | 44,248 | **47,893** | **1.08x** | 0.031 ms | **0.023 ms** |
| `PING_INLINE` | 45,290 | **47,619** | **1.05x** | 0.031 ms | **0.023 ms** |
| `GET` | 46,382 | **47,348** | **1.02x** | 0.031 ms | **0.023 ms** |
| `INCR` | 45,956 | **47,259** | **1.03x** | 0.031 ms | **0.023 ms** |

### Multi-Core Scaling (`4` parallel `valkey-benchmark` processes × `16` conns = `64` conns, `P=64`, `16B`)

| Workload | Valkey 8.1.0 (1t) | Valkey 8.1.0 (`--io-threads 4`) | `bloodkey 0.4.3` (`--shards 1`) | `bloodkey 0.4.3` (`--shards 4`) | `4s` vs Valkey 1t | `4s` vs Valkey 4io |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `PING_INLINE` | 2,375,451 | 2,362,184 | 10,946,824 | **11,552,399** | **4.86x** | **4.89x** |
| `GET` (`r=100k`) | 2,158,247 | 2,172,751 | 3,000,313 | **5,828,653** | **2.70x** | **2.68x** |
| `SET` (`r=100k`) | 1,519,178 | 1,415,429 | 2,663,721 | **5,231,805** | **3.44x** | **3.70x** |
| `INCR` (`r=100k`) | 2,092,033 | 2,372,363 | 2,499,316 | **5,116,356** | **2.45x** | **2.16x** |
| `SET` (hot key) | 1,651,174 | 1,917,090 | **7,142,611** | 6,627,659 | **4.01x** | **3.46x** |
| `LPUSH` | 1,696,812 | 2,042,079 | **5,798,850** | 4,932,267 | **2.91x** | **2.42x** |
| `ZADD` | 1,540,863 | 1,770,190 | **4,672,313** | 3,993,049 | **2.59x** | **2.26x** |

## Conformance & Security Testing

- **Blood unit & integration suite:** `blood test` (35 workspace test suites, `0` lint findings via `blood lint`).
- **Multi-core concurrency stress suite:** `tools/conformance/sharded_suite.py` (4/4 suites on `--shards 8`: 16-client cross-worker visibility, cross-bucket `MGET`/`MSET`/`DEL`/`KEYS`/`FLUSHDB`, 16-thread atomic pipelined `INCR`, and 12-thread mixed data-structure pipelines).
- **Security & protocol probes:** `python3 tools/conformance/security_probe.py ./target/bloodkey` (28/28 probes: pipelining, 1-byte split-TCP framing, HTTP `POST`/`Host:` rejection, bulk/multibulk pre-auth DoS bounds, `NOAUTH`/`WRONGPASS`, `CONFIG SET dbfilename` traversal block, `i64::MAX` TTL & `SCAN COUNT` overflow guards, untrusted `RESTORE` OOM & huge-TTL rejection, linear glob ReDoS guard, `LCS` DP OOM guard, and `HELLO SETNAME` control-char validation).
- **`valkey-py` RESP2 & RESP3 suite (MIT):** `tools/conformance/valkey_py_suite.py` (38/38 suites covering all core types, Valkey 8/9 `HEXPIRE`, HyperLogLog, Geospatial, Streams & Consumer Groups + `XREAD BLOCK`, ACL v2, Sandboxed Lua 5.1 Scripting, Pub/Sub, Transactions, Blocking ops, `SLOWLOG`/`MONITOR`, `DUMP`/`RESTORE`, `maxmemory` eviction, `SIGHUP` reload, RDB v11, native BKDB0001, and AOF + `BGREWRITEAOF`).
- **Upstream Valkey 8.1.0 Tcl suites (BSD-3-Clause, fetched out-of-tree):** `bash tools/conformance/run_valkey_tcl.sh ./target/bloodkey unit/bitfield unit/type/string unit/type/zset ...` (`unit/bitfield` 18/18, `unit/type/zset` 96/97 non-blocking, `unit/type/string` 83/85).

## License

MIT License — Copyright (c) 2026 Matt Croydon. See [LICENSE](LICENSE).
Upstream Valkey conformance tests and `src/commands/*.json` metadata remain under Valkey's BSD-3-Clause license and are fetched out-of-tree into gitignored `.cache/` by `tools/conformance/` rather than vendored into this repository.
