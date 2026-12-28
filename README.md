# bloodkey

**A clean-room, MIT-licensed reimplementation of the [Valkey](https://valkey.io/) 8.x API surface in [Blood](https://github.com/anomalyco/blood).**

## Highlights

- **228 / 243 (93.8%) top-level Valkey 8.1 commands — 100% of single-node Valkey 8.1** (see [CONFORMANCE.md](CONFORMANCE.md)), including **100% parity across 13 command groups**: **Connection**, **Strings** (incl. Valkey 8.1 `SET ... IFEQ` and `LCS IDX`), **Hashes** (incl. Valkey 8/9 per-field `HEXPIRE`/`HTTL`/`HPERSIST`), **Lists** (incl. `BLPOP`/`BRPOP`/`BLMOVE`/`BLMPOP`), **Sets**, **Sorted Sets** (32-level skip list + dict, incl. `BZPOPMIN`/`BZPOPMAX`/`BZMPOP`), **Bitmaps** (`BITFIELD`/`BITFIELD_RO`), **HyperLogLog** (`PFADD`/`PFCOUNT`/`PFMERGE`/`PFDEBUG`/`PFSELFTEST`), **Geospatial** (`GEOADD`/`GEODIST`/`GEOHASH`/`GEOSEARCH*`), **Streams & Consumer Groups** (`XADD`/`XRANGE`/`XREAD BLOCK`/`XGROUP`/`XREADGROUP`/`XACK`/`XPENDING`/`XCLAIM`/`XAUTOCLAIM`/`XINFO`), **Pub/Sub** (native RESP3 push frames `>`), **Transactions** (`MULTI`/`EXEC`/`DISCARD`/`WATCH`/`UNWATCH`), and **Scripting & Valkey Functions** (`EVAL`/`EVAL_RO`/`EVALSHA`/`SCRIPT` + `FUNCTION LOAD/LIST/STATS/DUMP/RESTORE/DELETE` + `FCALL`/`FCALL_RO` via Blood's zero-FFI `lua` package), plus **ACL v2**, `MOVE`, `ROLE`, `WAIT`/`WAITAOF`, `SHUTDOWN`, `LATENCY`, `COMMANDLOG`, and `LOLWUT`.
- **RESP2 + RESP3 + Inline wire protocol + Pure-Blood TLS 1.3 (`rediss://`)**: `HELLO 2`/`3`, pipelining, binary-safe keys & values, and zero-FFI sans-IO TLS 1.3 (`--tls-port`, `--tls-cert-file`, `--tls-key-file`) across both single-core and multi-core sharded reactors (dual-port or TLS-only `--port 0`, auto-SAN SNI matching, PEM key zeroization).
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

# Zero-config server on 127.0.0.1:6379 (single-core default), multi-core sharded, or TLS 1.3
./target/bloodkey
./target/bloodkey --shards auto
./target/bloodkey --port 0 --tls-port 6380 --tls-cert-file server.crt --tls-key-file server.key

# Query with bloodkey-cli (plaintext or TLS 1.3 rediss://)
./target/bloodkey-cli SET greeting "hello bloodkey" EX 60
./target/bloodkey-cli --tls --cacert ca.crt -h localhost -p 6380 PING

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

| Workload | Valkey 8.1.0 (1t) | Valkey 8.1.0 (`--io-threads 4`) | `bloodkey 0.6.0` (`--shards 1`) | `bloodkey 0.6.0` (`--shards 4`) | Best vs Valkey 1t | Best vs Valkey 4io |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `PING_INLINE` | 2,343,562 | 2,550,799 | **11,263,695** | 10,914,906 | **4.81x** | **4.42x** |
| `SET` (hot key) | 1,745,608 | 1,933,325 | **6,911,208** | 6,446,565 | **3.96x** | **3.57x** |
| `LPUSH` | 1,676,083 | 1,982,980 | **5,807,193** | 4,848,191 | **3.46x** | **2.93x** |
| `ZADD` | 1,430,035 | 1,883,694 | **4,998,347** | 4,259,137 | **3.50x** | **2.65x** |
| `GET` (`r=100k`) | 2,144,725 | 2,441,575 | 3,052,734 | **4,955,773** | **2.31x** | **2.03x** |
| `SET` (`r=100k`) | 1,461,766 | 1,679,864 | 2,734,519 | **4,621,826** | **3.16x** | **2.75x** |
| `INCR` (`r=100k`) | 2,067,746 | 2,407,098 | 2,416,559 | **4,086,039** | **1.98x** | **1.70x** |
| `HSET` (`r=100k`) | 1,450,221 | 1,717,397 | **2,946,173** | 2,740,347 | **2.03x** | **1.72x** |

### Pure-Blood Zero-FFI TLS 1.3 Throughput (`16` verified TLSv1.3 clients, `P=64`, `16B`)

| TLS 1.3 Workload | `bloodkey 0.6.0` (`--shards 1`) | `bloodkey 0.6.0` (`--shards 4`) |
| :--- | ---: | ---: |
| `TLS 1.3 PING` | **2,480,141 ops/sec** | 2,448,607 ops/sec |
| `TLS 1.3 SET` | **2,331,888 ops/sec** | 2,096,302 ops/sec |
| `TLS 1.3 GET` | 2,086,049 ops/sec | **2,271,010 ops/sec** |

## Conformance & Security Testing

- **Blood unit & integration suite:** `blood test` (41 workspace test suites — including live RESP2, RESP3, ACL v2, and verified TLS 1.3 `rediss://` round-trip tests via Blood's built-in `pkg/redis` client — and `0` lint findings via `blood lint`).
- **Multi-core concurrency stress suite:** `tools/conformance/sharded_suite.py` (4/4 suites on `--shards 8`: 16-client cross-worker visibility, cross-bucket `MGET`/`MSET`/`DEL`/`KEYS`/`FLUSHDB`, 16-thread atomic pipelined `INCR`, and 12-thread mixed data-structure pipelines).
- **Security & protocol probes:** `python3 tools/conformance/security_probe.py ./target/bloodkey` (48/48 probes: pipelining, 1-byte split-TCP framing, HTTP `POST`/`Host:` rejection, bulk/multibulk pre-auth DoS bounds, `NOAUTH`/`WRONGPASS`, `CONFIG SET dbfilename`/`tls-key-file`/`tls-cert-file` blocks, `i64::MAX` TTL/`SCAN COUNT`/`XREAD BLOCK`/`XCLAIM IDLE` overflow guards, untrusted `RESTORE` OOM & huge-TTL rejection, linear glob ReDoS guard, `LCS` DP OOM guard, `HELLO SETNAME` control-char validation, ACL v2 multi-key/blocking/Pub/Sub/`FCALL`/`SHUTDOWN` enforcement, Lua 5.1 infinite-loop step budget & `EVAL_RO`/`FCALL_RO` fail-closed write guard, `FUNCTION LOAD` duplicate/>256 fn caps & atomic `FUNCTION RESTORE FLUSH`, TLS 1.3 bad PEM fail-fast / plaintext rejection / malformed ClientHello / >256 KB pre-handshake flood, `GEOSEARCH` NaN/Inf rejection, and malformed `HYLL` rejection).
- **`valkey-py` RESP2 & RESP3 suite (MIT):** `tools/conformance/valkey_py_suite.py` (45/45 suites covering all core types, Valkey 8/9 `HEXPIRE`, HyperLogLog + `PFDEBUG`/`PFSELFTEST`, Geospatial, Streams & Consumer Groups + `XREAD BLOCK`, ACL v2, Sandboxed Lua 5.1 Scripting, Valkey Functions `LOAD`/`DUMP`/`RESTORE`/`FCALL`/`FCALL_RO`, `MOVE`/`ROLE`/`WAIT`/`WAITAOF`/`LATENCY`/`COMMANDLOG`/`LOLWUT`, Pub/Sub, Transactions, Blocking ops, `SLOWLOG`/`MONITOR`, `DUMP`/`RESTORE`, `maxmemory` eviction, `SIGHUP` reload, `SHUTDOWN NOSAVE` graceful exit, RDB v11, native BKDB0001, AOF + `BGREWRITEAOF`, and single-core + 4-shard TLS 1.3 `VerifyFull` + `bloodkey-cli --tls --cacert`).
- **Upstream Valkey 8.1.0 Tcl suites (BSD-3-Clause, fetched out-of-tree):** `bash tools/conformance/run_valkey_tcl.sh ./target/bloodkey unit/bitfield unit/type/string unit/type/zset ...` (`unit/bitfield` 18/18, `unit/type/zset` 96/97 non-blocking, `unit/type/string` 83/85).

## License

MIT License — Copyright (c) 2026 Matt Croydon. See [LICENSE](LICENSE).
Upstream Valkey conformance tests and `src/commands/*.json` metadata remain under Valkey's BSD-3-Clause license and are fetched out-of-tree into gitignored `.cache/` by `tools/conformance/` rather than vendored into this repository.
