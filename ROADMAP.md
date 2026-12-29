# bloodkey Roadmap

`bloodkey` targets full **Valkey 8.x** single-node API parity across clean, testable milestones.

## v0.1.0 — Foundation, RESP2/3, Multi-Format Config, Core Strings & Keys ✅
- Streaming RESP2 + RESP3 + inline wire parser & encoder (`pkg/resp`)
- Security & protocol hardening (bulk-length caps, depth limits, cross-protocol HTTP rejection, constant-time `AUTH`)
- Multi-format configuration auto-dispatched by extension (`.toml`, `.yml`/`.yaml`, `.json`, `.conf`) + CLI overrides
- Single-threaded `Poll` (kqueue/epoll) non-blocking server (`pkg/server`) with pipelining
- Multi-DB keyspace, passive + active millisecond TTL expiration
- `bloodkey-cli` built on Blood's official `pkg/redis`
- Out-of-tree Valkey Tcl conformance harness + `valkey-py` RESP2/3 runner + 20-probe security suite

## v0.2.0 — Core Data Structures ✅
- Hashes (16/16 + Valkey 8/9 field-level `HEXPIRE`/`HTTL`/`HPERSIST`)
- Lists (`std.VecDeque`: `LPUSH`/`RPUSH`, `LPOP`/`RPOP`, `LRANGE`, `LINDEX`, `LSET`, `LREM`, `LTRIM`, `LINSERT`, `LPOS`, `LMOVE`, `LMPOP`)
- Sets (17/17: `SADD`, `SREM`, `SMEMBERS`, `SISMEMBER`, `SMISMEMBER`, `SCARD`, `SPOP`, `SRANDMEMBER`, `SMOVE`, `SINTER`/`SINTERCARD`/`SUNION`/`SDIFF`, `SSCAN`)
- Sorted Sets (32-level Skip List + hash dict: `ZADD`, `ZRANGE`, `ZRANK`, `ZSCORE`, `ZINCRBY`, `ZPOPMIN`/`MAX`, `ZUNION`/`ZINTER`/`ZDIFF`, `ZSCAN`, `ZRANDMEMBER`)
- Bitmaps (7/7 incl. `BITFIELD`/`BITFIELD_RO`), `SORT`/`SORT_RO`, `LCS` (`LEN`/`IDX`), and `MEMORY USAGE`

## v0.3.0 — Pub/Sub, Transactions, Blocking Ops & Live TUI ✅
- Pub/Sub (9/9: `PUBLISH`, `SUBSCRIBE`, `PSUBSCRIBE`, `PUBSUB`, sharded `S*`, RESP3 push frames `>`)
- Transactions (5/5: `MULTI`, `EXEC`, `DISCARD`, `WATCH` with ABA-safe version CAS, `UNWATCH`, `EXECABORT`)
- Blocking ops (`BLPOP`, `BRPOP`, `BLMOVE`, `BRPOPLPUSH`, `BLMPOP`, `BZPOPMIN`, `BZPOPMAX`, `BZMPOP`)
- `SLOWLOG`, `MONITOR`, `SIGHUP` hot config reload, live `pkg/tui` dashboard (`bloodkey --tui`), and `bloodkey-cli --bench`

## v0.4.x — Persistence, Security Hardening & Multi-Core Performance ✅
- **v0.4.0**: Dual snapshot engine (`pkg/persist`: interoperable **Valkey RDB v11** with Jones CRC64 + native fast **`BKDB0001`** preserving Valkey 8/9 per-field Hash TTLs), Append-Only File (`appendonly`, `appendfsync`, replay, atomic `BGREWRITEAOF`), `SAVE`/`BGSAVE`/`LASTSAVE`/`DUMP`/`RESTORE`, and `maxmemory` + all 8 eviction policies
- **v0.4.1**: Adversarial security hardening (`dbfilename` traversal protection, pre-auth multibulk OOM guard, overflow-safe TTL/`SCAN COUNT`, untrusted `RESTORE` bounds, linear `O(N+M)` glob matcher, `LCS` DP cap, 32 MB TX cap, `MULTI`/`WATCH` caps, O(1) OS-append AOF, 28/28 security probes)
- **v0.4.2**: Single-core zero-alloc RESP span parser, flat open-addressed `KeyIndex`, borrowed-slice fast-path dispatch, zero-memmove RX cursor (**6.17M ops/sec**, **2.34x–3.46x** Valkey 8.1.0 on 1 core)
- **v0.4.3**: Multi-core sharded reactor (`--shards N` / `--shards auto`, 64 lock-striped buckets, 64-command pipeline lock-coalescing, lock-free `PING`, **11.55M ops/sec** `PING_INLINE`, **2x** multi-key scaling over 1 core)

## v0.5.x — Extended Valkey API Surface, Hardening & 100% Single-Node Parity ✅
- **v0.5.0**: HyperLogLog (`PFADD`/`PFCOUNT`/`PFMERGE`), Geospatial (10/10, 100%), Streams & Consumer Groups (15/15, 100% + `XREAD BLOCK` + RDB/BKDB/AOF persistence), ACL v2 multi-user auth, and zero-FFI Sandboxed Lua 5.1 scripting (`EVAL`/`EVAL_RO`/`EVALSHA`/`SCRIPT`).
- **v0.5.1**: Deep security & performance hardening (ACL v2 multi-key/channel/blocking/`EXEC` enforcement, fail-closed `EVAL_RO` allowlist, inline small-hash buffer, pre-compiled Lua bytecode cache, 36/36 security probes).
- **v0.5.2**: **100% single-node Valkey 8.1 parity (`228 / 243` = 93.8%, 13 command groups at 100%)** — Valkey Functions (`FUNCTION LOAD/LIST/STATS/DUMP/RESTORE/DELETE`, `FCALL`/`FCALL_RO`), `PFDEBUG`/`PFSELFTEST`, `MOVE`, `ROLE`, `WAIT`/`WAITAOF`, `SHUTDOWN`, `LATENCY`, `COMMANDLOG`, and `LOLWUT`.
- **v0.5.3**: Live end-to-end compatibility test suite against Blood's built-in `pkg/redis` client (RESP2 + RESP3 + ACL v2).

## v0.6.0 — Pure-Blood Sans-IO TLS 1.3, Hardening & Zero-Alloc HSET/ZADD ✅
- Pure-Blood, zero-FFI sans-IO **TLS 1.3 (`rediss://`)** across both single-core (`--shards 1`) and multi-core sharded (`--shards N|auto`) reactors (`--tls-port`, `--tls-cert-file`, `--tls-key-file`, dual-port or TLS-only `--port 0`, auto-SAN SNI matching, PEM key zeroization, `bloodkey-cli --tls/--cacert/--uri`), reaching **2.48M ops/sec over TLS 1.3**.
- Adversarial security hardening (**48/48** security probes: pre-handshake 256 KB TLS cap, 64-record per-wake decrypt budget, in-loop amplification caps, structural plaintext-leak guard, `FUNCTION LOAD` duplicate/>256 caps, atomic `FUNCTION RESTORE FLUSH`).
- Zero-alloc `Map.find` + `with_value_mut` large-hash `HSET`/`HGET` (**+36%** to **2.95M ops/sec**) and `ZADD` (**5.00M ops/sec**).

## v0.7.0 — Multi-Node Replication, FAILOVER, MIGRATE, TLS 1.3 Replication & Multi-Node TUI ✅
- Full Primary ↔ Replica replication (`REPLICAOF`/`SLAVEOF`, `PSYNC`/`SYNC`, `REPLCONF`, circular backlog partial resync, `replid2` promotion, real blocking `WAIT`, live `ROLE` & `INFO replication`, `READONLY`/`READWRITE`)
- Coordinated `FAILOVER`, live `MIGRATE` (`COPY`/`REPLACE`/`AUTH`/`KEYS`), and pure-Blood **TLS 1.3 encrypted replication** (`--tls-replication`, `--tls-ca-cert-file`, `--tls-ciphersuites`, `--tls-alpn`)
- Bidirectional live replication interop with real `valkey-server 8.1.0` (LZF/Intset/Listpack/Quicklist2 RDB v11/v12 decode)
- Multi-node `TOPOLOGY` panel in `bloodkey --tui` and live multi-node CI test suite (`tools/conformance/multinode_suite.py`)

## v0.8.0 — Valkey Cluster, Async Gossip, Quorum Failover & Cluster TUI ✅
- Full 16,384 hash-slot Valkey Cluster (`CLUSTER`, `ASKING`, `RESTORE-ASKING`, CRC16-XMODEM `{hash_tag}`, `MOVED`/`ASK`/`CROSSSLOT`, `READONLY` replica reads, live zero-downtime slot migration)
- Deadlock-free one-way async Cluster Bus gossip protocol (`port + 10000`), automatic `PFAIL`/`FAIL` detection, and quorum replica election & slot takeover
- Cluster-aware `bloodkey --tui` (`CLUSTER PRIMARY`/`CLUSTER REPLICA` badges + live slot health) and 6-node `ValkeyCluster` CI suite (`tools/conformance/cluster_suite.py`)
- Security & performance pass (**53/53** security probes, **11.93M** standalone `PING_INLINE`, **2.76M** TLS 1.3 `GET`, **7.40M** 3-primary `CLUSTER GET`)

## v0.8.1 — Protected `DEBUG` & Honest Zero-FFI `MODULE` (`242 / 243` = 99.6%) ✅
- Fail-closed `DEBUG` diagnostics (`enable-debug-command no|local|yes`, default `no`; `OBJECT`, order-independent `DIGEST`/`DIGEST-VALUE`, bounded `POPULATE`/`SLEEP`, `RELOAD`, `SET-ACTIVE-EXPIRE`, `HTSTATS`, `STRUCTSIZE`; crash triggers safely refused)
- Honest zero-FFI `MODULE` API surface (`MODULE LIST` → `[]`, `MODULE HELP`, gated `LOAD`/`LOADEX`/`UNLOAD` via `enable-module-command`)
- **16 of 17 Valkey 8.1 command groups at 100%** (`server` 30/30 = 100%), **55/55** security probes, **49/49** Blood tests

## v0.9.0 — Valkey Sentinel (`243 / 243` = 100% Valkey 8.1 Parity!), Cluster Fast Path & Final Security Pass ✅ (Current)
- Standalone `--sentinel` HA daemon (`sentinel.conf` + all 25 `SENTINEL` subcommands, `__sentinel__:hello` Pub/Sub peer discovery across primaries & replicas, `SDOWN` → `ODOWN` quorum consensus, Raft-style majority leader election, deterministic `replica-priority` / offset / `run_id` promotion & remaining replica reconfiguration, `+switch-master` Pub/Sub events, TILT mode, `FLUSHCONFIG`, and 3-Sentinel `valkey-py` `Sentinel` CI suite)
- **Optimization pass**: zero-alloc Cluster steady-state fast path (**11.90M** 3-primary `CLUSTER GET` **+61%**, **10.39M** `CLUSTER SET` **+49%**) + 8 new zero-alloc fast commands (`SADD` **5.88M**, `LPOP` **6.15M**, `SREM`, `RPOP`, `EXISTS`, `DEL`, `STRLEN`, `ZSCORE`) + **2.98M** TLS 1.3 `SET`
- **Final security pass**: **57/57** adversarial probes (Sentinel `NOAUTH`, command allowlist, script-injection refusal, CRLF/epoch-overflow/runid bounds), **52/52** Blood tests, `0` lint findings

## v0.9.2 — Blood 0.0.26 & OpenTelemetry OTLP/HTTP Tracing ✅ (Current)
- Pure-Blood `pkg/otel` integration (`pkg/server/otel.blood`, `OTEL_EXPORTER_OTLP_ENDPOINT` / `OTEL_SERVICE_NAME`, `db.system=valkey`, zero overhead when disabled so single-core/cluster fast paths stay untouched).

## Road to v1.0.0
- Production soak testing & 1.0 stability guarantee
- Wire-level TLS 1.3 `CertificateRequest` mTLS (`--tls-auth-clients`) once Blood's `pkg/tls` exposes RFC 8446 client-certificate handshake messages natively
- Cluster TLS bus & multi-shard cluster mode

## Blood Edge Workers State Layer (`bloodkey` + `petard` + `bloodbal`)
`bloodkey` is planned as the high-speed state, KV, cache, and event layer for a lightweight, pure-Blood **Cloudflare Workers-style** platform:
- **Workers KV & Cache backend for [`petard`](https://github.com/mcroydon/petard)**: First-class RESP2/3 backing for `petard`'s capability-gated `KV_GET` / `KV_SET` hypercalls, with per-worker namespace prefixes, ACL v2 key-pattern isolation, and millisecond TTLs.
- **Event & Stream triggers**: Fan out `bloodkey` Streams (`XADD`/`XREADGROUP`) and Pub/Sub messages directly into sub-millisecond `petard` Blood/Wasm/Lua worker invocations.
- **Distributed edge counters for [`bloodbal`](https://github.com/mcroydon/bloodbal)**: Atomic rate-limit buckets, sliding-window quotas, and live routing metadata shared across `bloodbal` ingress workers.
