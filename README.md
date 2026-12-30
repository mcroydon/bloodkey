# bloodkey

**A clean-room, MIT-licensed reimplementation of the [Valkey](https://valkey.io/) 8.x API surface in [Blood `0.0.28`](https://github.com/anomalyco/blood) (`0 unsafe`, `0` lint findings, statically-linked AWS-LC TLS 1.3, OpenTelemetry).**

## Highlights

- **243 / 243 (100.0%) top-level Valkey 8.1 commands — 100% parity across all 17 of 17 command groups** (see [CONFORMANCE.md](CONFORMANCE.md)): **Sentinel (1/1 — all 25 subcommands)**, **Server (30/30)** (`ACL` v2, `DEBUG` gated by `enable-debug-command`, honest zero-FFI `MODULE`, `REPLICAOF`/`SLAVEOF`, `PSYNC`/`SYNC`, `REPLCONF`, `FAILOVER`, `ROLE`, `WAIT`/`WAITAOF`, `SHUTDOWN`, `LATENCY`, `COMMANDLOG`, `LOLWUT`), **Cluster (4/4)**, **Generic (29/29)**, **Connection (8/8)**, **Strings (22/22)** (incl. Valkey 8.1 `SET ... IFEQ` and `LCS IDX`), **Hashes (16/16)** (incl. Valkey 8/9 per-field `HEXPIRE`/`HTTL`/`HPERSIST`), **Lists (22/22)** (incl. `BLPOP`/`BRPOP`/`BLMOVE`/`BLMPOP`), **Sets (17/17)**, **Sorted Sets (35/35)** (32-level skip list + dict, incl. `BZPOPMIN`/`BZPOPMAX`/`BZMPOP`), **Bitmaps (7/7)** (`BITFIELD`/`BITFIELD_RO`), **HyperLogLog (5/5)** (`PFADD`/`PFCOUNT`/`PFMERGE`/`PFDEBUG`/`PFSELFTEST`), **Geospatial (10/10)** (`GEOADD`/`GEODIST`/`GEOHASH`/`GEOSEARCH*`), **Streams & Consumer Groups (15/15)** (`XADD`/`XRANGE`/`XREAD BLOCK`/`XGROUP`/`XREADGROUP`/`XACK`/`XPENDING`/`XCLAIM`/`XAUTOCLAIM`/`XINFO`), **Pub/Sub (9/9)** (native RESP3 push frames `>`), **Transactions (5/5)** (`MULTI`/`EXEC`/`DISCARD`/`WATCH`/`UNWATCH`), and **Scripting & Valkey Functions (8/8)** (`EVAL`/`EVAL_RO`/`EVALSHA`/`SCRIPT` + `FUNCTION LOAD/LIST/STATS/DUMP/RESTORE/DELETE` + `FCALL`/`FCALL_RO` via Blood's zero-FFI `lua` package).
- **Valkey Sentinel, Valkey Cluster & Multi-Node Replication**:
  - **Valkey Sentinel (`--sentinel`)**: Full HA monitoring & automatic failover daemon (`sentinel.conf` + all 25 `SENTINEL` subcommands, `__sentinel__:hello` Pub/Sub discovery across primaries & replicas, `SDOWN` → `ODOWN` quorum consensus, Raft-style majority leader election, deterministic `replica-priority` / offset / `run_id` promotion, remaining replica reconfiguration, `+switch-master` Pub/Sub events, TILT mode, and `FLUSHCONFIG`) — verified with real `valkey-py` `Sentinel` clients across 3-Sentinel topologies.
  - **Valkey Cluster (`--cluster-enabled`)**: Full 16,384 hash-slot ownership table, precomputed CRC16-XMODEM `{hash_tag}` routing, `-MOVED`/`-ASK`/`CROSSSLOT`, `ASKING`, `RESTORE-ASKING`, `READONLY` replica reads, complete `CLUSTER` control plane (`NODES`/`SLOTS`/`SHARDS`/`ADDSLOTS*`/`SETSLOT`/`MEET`/`REPLICATE`/`FAILOVER`/etc.), deadlock-free async Cluster Bus gossip (`port + 10000`), automatic `PFAIL`/`FAIL` detection, and quorum replica election & slot takeover — tested end-to-end with real `valkey-py` `ValkeyCluster` across 6-node topologies.
  - **Primary ↔ Replica Replication & Interop**: `REPLICAOF`/`SLAVEOF`, `PSYNC`/`SYNC` circular-backlog partial resync (`+CONTINUE`), `REPLCONF ACK`, real blocking `WAIT`, coordinated `FAILOVER`, live `MIGRATE`, **TLS 1.3 encrypted replication** (`--tls-replication`, `--tls-ca-cert-file`, `--tls-ciphersuites`, `--tls-alpn`), and **bidirectional live replication interop with real `valkey-server 8.1.0`** (LZF/Intset/Listpack/Quicklist2 RDB decoding).
- **RESP2 + RESP3 + Inline wire protocol + Statically-Linked AWS-LC TLS 1.3 (`rediss://`)**: `HELLO 2`/`3`, pipelining, binary-safe keys & values, and non-blocking TLS 1.3 via Blood `0.0.28`'s `tls.awslc` service (`--tls-port`, `--tls-cert-file`, `--tls-key-file`) across both single-core and multi-core sharded reactors (dual-port or TLS-only `--port 0`, auto-SAN SNI matching, PEM key zeroization, zero dynamic `libssl`/`libcrypto` links).
- **OpenTelemetry Observability (`pkg/otel`)**: Built-in OTLP/HTTP JSON command tracing (`OTEL_EXPORTER_OTLP_ENDPOINT`) alongside live `INFO`, `SLOWLOG`, `LATENCY`, `COMMANDLOG`, and `bloodkey --tui`.
- **Single-threaded & Multi-core Sharded `std.sys.Poll` (kqueue/epoll) reactors**: lock-free single-threaded Valkey-exact execution by default (`--shards 1`), plus opt-in multi-core sharded mode (`--shards N` / `--shards auto`, 64 lock-striped buckets, pipeline lock-coalescing, lock-free `PING`), graceful `SIGINT`/`SIGTERM` shutdown, and `SIGHUP` live configuration reload.
- **Dual-mode Persistence (`pkg/persist`)**:
  - **Valkey-compatible RDB v11/v12** (`valkey_compat = true`, `snapshot_format = "rdb"`, default) with standard Jones/Valkey CRC64 checksums, LZF/Listpack/Intset/Quicklist2 decoding, plus `SAVE`, `BGSAVE`, `LASTSAVE`, `DUMP`, and `RESTORE`.
  - **Native Fast `BKDB0001`** (`valkey_compat = false` / `--no-valkey-compat` or `snapshot_format = "bkdb"`): zero-varint little-endian binary snapshots with CRC64 integrity that also persist Valkey 8/9 per-field Hash TTLs losslessly.
  - **Append-Only File (AOF)**: `appendonly`, `appendfsync` (`always`/`everysec`/`no`), crash-safe replay, and atomic `BGREWRITEAOF`.
- **Memory Accounting & Eviction**: `maxmemory` and all 8 Valkey eviction policies (`noeviction`, `allkeys-lru`, `volatile-lru`, `allkeys-lfu`, `volatile-lfu`, `allkeys-random`, `volatile-random`, `volatile-ttl`).
- **Multi-format Configuration by Filename Extension**: `.toml` (default), `.yml`/`.yaml`, `.json`, and `.conf` (`valkey.conf` subset with `512mb`/`1gb` units), plus zero-config CLI flags.
- **Hardened RESP, TLS & Cluster Bus Parsers**: `proto-max-bulk-len`, query buffer limits, RESP3 nesting depth limits, `i64` overflow & negative-count guards, constant-time `AUTH`, immediate disconnect on cross-protocol HTTP `POST`/`Host:` smuggling, bounded cluster-bus framing, and 53 automated adversarial security probes.
- **Built-in Companion Tools**:
  - `bloodkey --tui`: live interactive terminal dashboard built on Blood's `pkg/tui` + `pkg/redis` (ops/sec sparkline, hit rate, connected clients, keyspace, live `SLOWLOG`, plus a **Multi-Node & Cluster `TOPOLOGY` panel** with `PRIMARY`/`REPLICA`/`CLUSTER PRIMARY`/`CLUSTER REPLICA` badges, replication offset/lag, and slot health).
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

| Workload | Valkey 8.1.0 (1t) | Valkey 8.1.0 (`--io-threads 4`) | `bloodkey 0.9.0` (`--shards 1`) | `bloodkey 0.9.0` (`--shards 4`) | Best vs Valkey 1t | Best vs Valkey 4io |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `PING_INLINE` | 2,335,546 | 2,381,106 | 11,326,401 | **11,616,833** | **4.97x** | **4.88x** |
| `SET` (hot key) | 1,695,921 | 1,977,310 | **7,130,782** | 6,613,873 | **4.20x** | **3.61x** |
| `GET` (`r=100k`) | 2,239,183 | 2,578,946 | 3,362,995 | **6,253,663** | **2.79x** | **2.42x** |
| `LPUSH` | 1,691,003 | 2,020,937 | **5,946,915** | 4,948,461 | **3.52x** | **2.94x** |
| `SET` (`r=100k`) | 1,532,647 | 1,774,159 | 2,903,773 | **5,743,160** | **3.75x** | **3.24x** |
| `INCR` (`r=100k`) | 2,240,720 | 2,573,740 | 2,674,591 | **5,363,695** | **2.39x** | **2.08x** |
| `ZADD` | 1,504,238 | 1,882,113 | **5,021,011** | 4,350,553 | **3.34x** | **2.67x** |
| `HSET` (`r=100k`) | 1,493,278 | 1,822,612 | **3,225,402** | 3,172,933 | **2.16x** | **1.77x** |

### Additional Zero-Alloc Fast Paths (`-c 50 -P 64 -d 16`)

| Command | Valkey 8.1.0 (ops/sec) | `bloodkey 0.9.0` (ops/sec) | Speedup |
| :--- | ---: | ---: | ---: |
| `LPOP` | 1,680,672 | **6,153,846** | **3.66x** |
| `LPUSH` | 1,777,778 | **6,153,846** | **3.46x** |
| `SADD` | 2,259,887 | **5,882,352** | **2.60x** |

### TLS 1.3 Throughput (`16` verified TLSv1.3 clients, `P=64`, `16B`, measured on `bloodkey 0.9.0`)

| TLS 1.3 Workload | `bloodkey 0.9.0` (`--shards 1`) | `bloodkey 0.9.0` (`--shards 4`) |
| :--- | ---: | ---: |
| `TLS 1.3 SET` | 2,760,873 ops/sec | **2,978,340 ops/sec** |
| `TLS 1.3 GET` | **2,731,529 ops/sec** | 2,702,371 ops/sec |
| `TLS 1.3 PING` | 2,536,703 ops/sec | **2,582,298 ops/sec** |

### Live 3-Primary Valkey Cluster Throughput (`3 primaries × 16` conns, `P=64`, `16B`, `valkey-benchmark`)

| Cluster Workload | Aggregate Throughput | Per-Primary Average |
| :--- | ---: | ---: |
| `CLUSTER GET` | **11,898,532 ops/sec** | ~3.97M ops/sec |
| `CLUSTER SET` | **10,389,610 ops/sec** | ~3.46M ops/sec |

## Conformance & Security Testing

- **Blood unit & integration suite:** `blood test` (52 workspace test suites — including live RESP2, RESP3, ACL v2, verified TLS 1.3 `rediss://` via Blood's `pkg/redis`, replication backlog/offset, CRC16-XMODEM `{hash_tag}` slot vectors, `DEBUG`/`MODULE` gates & order-independent `DEBUG DIGEST`, Sentinel replica selection & `sentinel.conf` parsing, and `tui.TestApp` + `tui.lint_layout` Cluster TUI layout checks — and `0` lint findings via `blood lint`).
- **3-Sentinel HA Failover suite:** `tools/conformance/sentinel_suite.py` (4/4 suites: 3-Sentinel + 1-Primary + 2-Replica `__sentinel__:hello` auto-discovery & all core subcommands, real **`valkey-py` `Sentinel`** client discovery & read/write, automatic Primary `SIGKILL` crash failover promoting the priority-10 replica with `+switch-master` Pub/Sub & remaining replica reconfiguration, and manual `SENTINEL FAILOVER` + `MONITOR`/`SET`/`RESET`/`REMOVE`/`FLUSHCONFIG`).
- **6-Node Valkey Cluster suite:** `tools/conformance/cluster_suite.py` (5/5 suites: 6-node bootstrap & async gossip convergence, `MOVED`/`CROSSSLOT`/`{hash_tag}`/`SELECT`/`READONLY`, real **`valkey-py` `ValkeyCluster`** client, live zero-downtime slot migration with `ASK`/`ASKING`/`RESTORE-ASKING`, and Primary `SIGKILL` → `FAIL` → quorum replica election & automatic slot takeover).
- **Multi-Node Replication & Valkey 8.1 Interop suite:** `tools/conformance/multinode_suite.py` (5/5 suites: 3-node Primary + 2 Replicas with `PSYNC` partial resync & blocking `WAIT`, coordinated `FAILOVER`, live `MIGRATE`, AWS-LC TLS 1.3 encrypted replication, and bidirectional live replication with real `valkey-server 8.1.0`).
- **Multi-core concurrency stress suite:** `tools/conformance/sharded_suite.py` (4/4 suites on `--shards 8`: 16-client cross-worker visibility, cross-bucket `MGET`/`MSET`/`DEL`/`KEYS`/`FLUSHDB`, 16-thread atomic pipelined `INCR`, and 12-thread mixed data-structure pipelines).
- **Security & protocol probes:** `python3 tools/conformance/security_probe.py ./target/bloodkey` (57/57 probes: pipelining, 1-byte split-TCP framing, HTTP `POST`/`Host:` rejection, bulk/multibulk pre-auth DoS bounds, `NOAUTH`/`WRONGPASS`, `CONFIG SET dbfilename`/`tls-key-file`/`tls-cert-file`/`tls-ca-cert-file`/`cluster-enabled`/`enable-debug-command`/`enable-module-command` blocks, `i64::MAX` TTL/`SCAN COUNT`/`XREAD BLOCK`/`XCLAIM IDLE` overflow guards, untrusted `RESTORE` OOM & huge-TTL rejection, linear glob ReDoS guard, `LCS` DP OOM guard, `HELLO SETNAME` control-char validation, ACL v2 multi-key/blocking/Pub/Sub/`FCALL`/`SHUTDOWN`/`REPLICAOF`/`CLUSTER`/`DEBUG`/`MODULE`/`SENTINEL` enforcement, Lua 5.1 infinite-loop step budget & `EVAL_RO`/`FCALL_RO` fail-closed write guard, `FUNCTION LOAD` duplicate/>256 fn caps & atomic `FUNCTION RESTORE FLUSH`, TLS 1.3 bad PEM fail-fast / plaintext rejection / malformed ClientHello / >256 KB pre-handshake flood, replication hostname/RDB/MIGRATE caps, Cluster invalid slot/CRLF/`SELECT 1`/`CROSSSLOT` & malformed/70 KB/HTTP cluster-bus flood resilience, `DEBUG` default-off & crash-trigger refusal / `POPULATE` & `SLEEP` bounds, Sentinel `NOAUTH`/non-sentinel isolation/data & `PUBLISH` block/script-injection block/CRLF & epoch overflow & runid bounds, `GEOSEARCH` NaN/Inf rejection, and malformed `HYLL` rejection).
- **`valkey-py` RESP2 & RESP3 suite (MIT):** `tools/conformance/valkey_py_suite.py` (45/45 suites covering all core types, Valkey 8/9 `HEXPIRE`, HyperLogLog + `PFDEBUG`/`PFSELFTEST`, Geospatial, Streams & Consumer Groups + `XREAD BLOCK`, ACL v2, Sandboxed Lua 5.1 Scripting, Valkey Functions `LOAD`/`DUMP`/`RESTORE`/`FCALL`/`FCALL_RO`, `MOVE`/`ROLE`/`WAIT`/`WAITAOF`/`LATENCY`/`COMMANDLOG`/`LOLWUT`, Pub/Sub, Transactions, Blocking ops, `SLOWLOG`/`MONITOR`, `DUMP`/`RESTORE`, `maxmemory` eviction, `SIGHUP` reload, `SHUTDOWN NOSAVE` graceful exit, RDB v11, native BKDB0001, AOF + `BGREWRITEAOF`, and single-core + 4-shard TLS 1.3 `VerifyFull` + `bloodkey-cli --tls --cacert`).
- **Upstream Valkey 8.1.0 Tcl suites (BSD-3-Clause, fetched out-of-tree):** `bash tools/conformance/run_valkey_tcl.sh ./target/bloodkey unit/bitfield unit/type/string unit/type/zset ...` (`unit/bitfield` 18/18, `unit/type/zset` 96/97 non-blocking, `unit/type/string` 83/85).

## License

MIT License — Copyright (c) 2026 Matt Croydon. See [LICENSE](LICENSE).
Upstream Valkey conformance tests and `src/commands/*.json` metadata remain under Valkey's BSD-3-Clause license and are fetched out-of-tree into gitignored `.cache/` by `tools/conformance/` rather than vendored into this repository.
