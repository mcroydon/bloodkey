# Changelog

All notable changes to `bloodkey` are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.9.1] — 2026-12-28

Built and verified on **Blood `0.0.26`**.

### Changed
- **Blood `0.0.26` toolchain & dependency upgrade**: Updated `workspace.blood`, all 12 locked dependencies in `package.lock`, and SHA-pinned `setup-blood` workflows (`ci.yml`, `release.yml`, `blood-bump.yml`) to Blood `0.0.26` (`5e39bf1df33b6f948a10ad29dc8060682bf0233d`).
- **TUI API update (`app/bloodkey/dashboard.blood`)**: Updated `tui.Color` to `ui.tokens.PackedColor` for Blood `0.0.26` compatibility (`52/52` tests passing, `0` lint findings).

## [0.9.0] — 2026-12-28

**`243 / 243` (100.0%) top-level Valkey 8.1 API parity — all 17 of 17 command groups at 100%!** Adds the standalone **Valkey Sentinel (`--sentinel`)** HA daemon, a major **Valkey Cluster + fast-path optimization pass** (**11.90M ops/sec** 3-primary `CLUSTER GET` / **+61%**, **10.39M** `CLUSTER SET` / **+49%**, **6.15M** `LPOP`, **5.88M** `SADD`, **2.98M** TLS 1.3 `SET`), and a **final security pass** (**57/57** adversarial probes, **52/52** Blood tests, **4/4** 3-Sentinel HA failover & `valkey-py` `Sentinel` suites).

### Added
- **Valkey Sentinel HA Daemon (`pkg/server/sentinel.blood`, `pkg/server/sentinel_tests.blood`, `pkg/config/config.blood`, `app/bloodkey/main.blood`)**:
  - Standalone `--sentinel` mode (default port `26379`) with full `sentinel.conf` directive support (`sentinel monitor`, `down-after-milliseconds`, `failover-timeout`, `parallel-syncs`, `auth-pass`, `auth-user`, `announce-ip`, `announce-port`, `sentinel-user`, `sentinel-pass`, `resolve-hostnames`, `announce-hostnames`, `myid`) plus `--sentinel-monitor` / `--sentinel-down-after-ms` CLI flags.
  - All 25 Valkey `SENTINEL` subcommands (both Valkey 8.0+ `PRIMARY`/`PRIMARIES`/`GET-PRIMARY-ADDR-BY-NAME`/`IS-PRIMARY-DOWN-BY-ADDR` and legacy `MASTER`/`MASTERS`/`GET-MASTER-ADDR-BY-NAME`/`IS-MASTER-DOWN-BY-ADDR` aliases, plus `REPLICAS`/`SLAVES`, `SENTINELS`, `CKQUORUM`, `MONITOR`, `REMOVE`, `SET`, `FAILOVER [COORDINATED]`, `RESET`, `FLUSHCONFIG`, `CONFIG GET|SET`, `INFO-CACHE`, `MYID`, `PENDING-SCRIPTS`, `DEBUG`, `SIMULATE-FAILURE`, `HELP`), `ROLE` → `["sentinel", [...]]`, and `# Sentinel` in `INFO`.
  - Persistent Poll-driven `__sentinel__:hello` Pub/Sub subscriptions across **both primaries and replicas** for zero-config peer auto-discovery and config-epoch propagation, plus deadlock-free async Poll-driven `IS-MASTER-DOWN-BY-ADDR` peer RPCs.
  - Full `SDOWN` → `ODOWN` quorum consensus, Raft-style majority leader election (`max(quorum, (N/2)+1)`), deterministic Valkey replica selection (`!s_down`, `replica-priority > 0`, lowest priority → highest offset → smallest `run_id`), automatic `REPLICAOF NO ONE` promotion & remaining replica reconfiguration, live Sentinel Pub/Sub events (`+sdown`, `+odown`, `+elected-leader`, `+switch-master`, `+slave`, `+sentinel`, `+tilt`, etc.), TILT mode protection, and `SENTINEL FLUSHCONFIG`.
  - Added server `run_id` in `INFO # Server` and configurable `replica-priority` / `slave-priority` (`--replica-priority`, `CONFIG GET/SET`, `INFO # Replication`).
- **3-Sentinel HA Conformance Suite (`tools/conformance/sentinel_suite.py`, `.github/workflows/ci.yml`)**:
  - Spins up 1 Primary + 2 priority-differentiated Replicas (`10` vs `50`) + 3 Sentinels (`quorum=2`), verifying `__sentinel__:hello` discovery, real `valkey-py` `Sentinel` client (`discover_master`/`discover_slaves`/`master_for`/`slave_for`), automatic primary `SIGKILL` crash failover to the priority-10 replica with `+switch-master` Pub/Sub and live replica reconfiguration, manual `SENTINEL FAILOVER`, runtime `MONITOR`/`SET`/`RESET`/`REMOVE`, and `FLUSHCONFIG` disk persistence. Wired into GitHub Actions CI.

### Performance
- **Zero-Alloc Valkey Cluster Fast Path (`pkg/server/cluster.blood`, `pkg/server/server.blood`)**: Added O(1) `cluster_fast_span_allowed` routing directly onto the zero-allocation span dispatcher for steady-state primary slots, boosting 3-primary **`CLUSTER GET` by +61%** (`7.40M → 11.90M ops/sec`, ~4.0M/shard) and **`CLUSTER SET` by +49%** (`6.95M → 10.39M ops/sec`, ~3.46M/shard).
- **8 New Zero-Alloc Fast Commands (`pkg/store/fast_ops.blood`, `pkg/dispatch/fast_dispatch.blood`, `pkg/server/sharded.blood`)**: Added borrowed-slice zero-alloc fast paths (single-core + 64-bucket sharded lock-coalescing) for `SADD` (**5.88M ops/sec**, **2.60x** Valkey), `SREM`, `LPOP` (**6.15M ops/sec**, **3.66x** Valkey), `RPOP`, `EXISTS`, `DEL`, `STRLEN`, and `ZSCORE`, alongside **`6.25M` `GET r=100k`**, **`5.36M` `INCR r=100k`**, and **`2.98M` TLS 1.3 `SET`**.

### Security
- **Sentinel Hardening (`pkg/server/sentinel.blood`, `pkg/dispatch/acl.blood`)**: Enforced Sentinel-mode command allowlist (blocking data commands & `PUBLISH`), `NOAUTH`/ACL v2 `@admin`/`@sentinel` gating, non-sentinel isolation, disabled shell script execution (`notification-script`/`client-reconfig-script`), strict 40-hex runid & host-token validation, epoch overflow cap (`<= 1e12`), and bounded peer/master/replica tables.
- **Security Probes (`tools/conformance/security_probe.py`)**: Expanded from 55 to **57/57** passing adversarial probes.

## [0.8.1] — 2026-12-28

Protected **`DEBUG`** diagnostics and honest zero-FFI **`MODULE`** API surface, reaching **`242 / 243` (99.6%) top-level Valkey 8.1 parity** with **16 of 17 command groups at 100%** (including `server` 30/30 = 100%), **55/55** security probes, and **49/49** Blood tests.

### Added
- **Protected `DEBUG` Diagnostics (`pkg/dispatch/debug_module_cmds.blood`, `pkg/server/persist_cmds.blood`)**:
  - Fail-closed production default (`enable-debug-command no`) configurable via `--enable-debug-command no|local|yes` and all 4 config formats (`.toml`, `.yaml`/`.yml`, `.json`, `.conf`). `local` permits access only when bound to loopback (`127.0.0.1` / `::1` / `localhost`).
  - Implements `DEBUG HELP`, `OBJECT`, order-independent 40-hex XOR `DIGEST`, `DIGEST-VALUE`, `POPULATE` (bounded to 1M keys / 1 MB values + `maxmemory` checks), `RELOAD [SAVE|NOSAVE|MERGE]`, `SLEEP` (bounded `0..30s`), `SET-ACTIVE-EXPIRE`, `HTSTATS`, `STRUCTSIZE`, `QUICKLIST-PACKED-THRESHOLD`, `LISTPACK-ENTRIES`, and `ERROR`.
  - Safely refuses destructive crash subcommands (`SEGFAULT`, `OOM`, `PANIC`, `ASSERT`, `CRASH-AND-RECOVER`, `RESTART`) even when enabled.
- **Honest Zero-FFI `MODULE` Surface (`pkg/dispatch/debug_module_cmds.blood`)**:
  - Always-safe read-only `MODULE LIST` (returns `[]`) and `MODULE HELP` for client/tooling compatibility.
  - Mutating subcommands (`LOAD`, `LOADEX`, `UNLOAD`) are gated by `enable-module-command` (default `"no"`) and honestly report that dynamic C `.so` module loading is unsupported in this pure-Blood zero-FFI build when enabled.

### Security
- **Immutable Protected Config & ACL v2 Enforcement**: Blocked `CONFIG SET enable-debug-command` and `CONFIG SET enable-module-command` at runtime, added `DEBUG`, `MODULE`, `CLUSTER`, and replication commands to `@admin`/`@dangerous` ACL categories, and expanded `tools/conformance/security_probe.py` to **55/55** passing probes.

## [0.8.0] — 2026-12-28

Full **Valkey Cluster** (16,384 hash slots, CRC16-XMODEM `{hash_tag}` routing, `MOVED`/`ASK`/`CROSSSLOT`, `CLUSTER` control plane, `ASKING`/`RESTORE-ASKING`, deadlock-free async gossip bus, automatic failure detection & quorum replica election, 6-node `ValkeyCluster` suite), **Cluster TUI**, **53/53** security probes, **46/46** Blood tests, and verified zero-regression performance (**11.93M ops/sec** `PING_INLINE`, **7.40M ops/sec** 3-primary `CLUSTER GET`, **2.76M ops/sec** TLS 1.3 `GET`).

### Added
- **Valkey Cluster Routing & Control Plane (`pkg/server/cluster.blood`, `pkg/server/cluster_tests.blood`, `pkg/server/server.blood`)**:
  - 256-entry precomputed CRC16-XMODEM table + `{hash_tag}` key-slot hashing (`cluster_key_slot`) matching canonical Valkey test vectors.
  - O(1) 16,384-slot ownership table with zero-alloc single-key routing fast path, multi-key `CROSSSLOT` validation, `SELECT > 0` rejection, `-MOVED` / `-ASK` redirects, `ASKING`, `RESTORE-ASKING` (also used by `MIGRATE` in cluster mode), and `READONLY` replica read routing.
  - Full `CLUSTER` command suite: `KEYSLOT`, `MYID`, `MYSHARDID`, `INFO`, `NODES`, `SLOTS`, `SHARDS` (RESP2 & RESP3), `ADDSLOTS`, `ADDSLOTSRANGE`, `DELSLOTS`, `DELSLOTSRANGE`, `SETSLOT` (`IMPORTING`/`MIGRATING`/`STABLE`/`NODE`), `COUNTKEYSINSLOT`, `GETKEYSINSLOT`, `MEET`, `REPLICATE` (auto-wiring `v0.7.0` `ReplicaLink`), `FAILOVER`, `BUMPEPOCH`, `FORGET`, `RESET` (`HARD`/`SOFT`), `REPLICAS`/`SLAVES`, `COUNT-FAILURE-REPORTS`, `LINKS`, and `SAVECONFIG`.
  - Deadlock-free **one-way async Cluster Bus Gossip Protocol** (`port + 10000`, `BKCL1` framed `MEET`/`PING`/`PONG`/`UPDATE`/`FAIL`/`VOTE_REQ`/`VOTE_ACK` with 40ms bounded Poll reads): automatic `PFAIL`/`FAIL` detection and quorum replica election & slot takeover on primary crash.
- **Cluster Configuration & CLI (`pkg/config/config.blood`, `app/bloodkey/main.blood`, `pkg/dispatch/meta.blood`)**:
  - Added `cluster_enabled`, `cluster_node_timeout_ms`, `cluster_announce_ip`, `cluster_announce_port`, `cluster_announce_bus_port` across `.toml`, `.yaml`/`.yml`, `.json`, and `.conf`, plus `--cluster-enabled`, `--cluster-node-timeout`, `--cluster-announce-ip`, `--cluster-announce-port`, `--cluster-announce-bus-port`, `# Cluster` in `INFO`, and `CONFIG GET cluster-*`.
- **Cluster TUI (`app/bloodkey/dashboard.blood`)**:
  - Live `CLUSTER PRIMARY` / `CLUSTER REPLICA` header badges and cluster state (`cluster ok 6n 16384/16384`) inside the `TOPOLOGY` panel, verified with a new `tui.TestApp` + `tui.lint_layout` Cluster Replica test (`0` layout warnings).
- **6-Node Cluster Conformance Suite (`tools/conformance/cluster_suite.py`, `.github/workflows/ci.yml`)**:
  - Tests 6-node (3 primary + 3 replica) bootstrap & gossip convergence, `MOVED`/`CROSSSLOT`/`{hash_tag}`/`SELECT`/`READONLY`, real **`valkey-py` `ValkeyCluster`** client operations, live zero-downtime slot migration (`ASK`/`ASKING`/`RESTORE-ASKING`), and primary `SIGKILL` → `FAIL` → quorum replica election & automatic slot takeover. Wired into GitHub Actions CI.

### Security
- **Cluster Bus & Control-Plane Hardening (`pkg/server/cluster.blood`, `pkg/dispatch/acl.blood`)**:
  - Enforced `CLUSTER_MAX_PEERS = 256`, strict 40-hex node ID validation, host-token validation on all peer IPs/`VOTE_REQ` frames, max 264 lines / 64 KB cap per cluster bus frame, self-`FAIL` rejection, non-admin ACL gating on `CLUSTER`, and protected read-only `CONFIG SET cluster-enabled`.
- **Security Probes (`tools/conformance/security_probe.py`)**: Expanded from 51 to **53/53** passing adversarial probes (adding Cluster ACL/config/slot-bounds/CRLF/`SELECT 1`/`CROSSSLOT` and malformed/70 KB/HTTP cluster-bus flood resilience probes).

### Performance
- **Zero Standalone Regression & New Highs**: Zero-overhead `!cluster.enabled` standalone guard and zero-alloc single-key cluster slot check — **`11.93M ops/sec`** `PING_INLINE` (**5.32x** Valkey 1t / **4.59x** Valkey 4io), **`7.21M`** `SET` hotkey (**4.42x**), **`6.02M`** `GET r=100k` (**2.75x**), **`5.79M`** `SET r=100k` (**3.75x**), **`3.41M`** `HSET r=100k` (**2.30x**), and **`2.76M ops/sec`** verified TLS 1.3 `GET`.
- **Live 3-Primary Valkey Cluster Throughput (`3 primaries × 16c, P=64`, `valkey-benchmark`)**: **`7.40M ops/sec`** `CLUSTER GET` (~2.47M/shard) and **`6.95M ops/sec`** `CLUSTER SET` (~2.32M/shard).

## [0.7.0] — 2026-12-28

Multi-node **Primary ↔ Replica Replication**, **TLS 1.3 Encrypted Replication**, coordinated **`FAILOVER`**, live **`MIGRATE`**, **bidirectional `valkey-server` 8.1 replication interop**, and a **Multi-Node Topology TUI** (**51/51** security probes, **5/5** multi-node + Valkey interop suites, **43/43** Blood tests).

### Added
- **Valkey-Compatible Replication Engine (`pkg/server/replication.blood`, `pkg/server/server.blood`)**:
  - Full `REPLICAOF`/`SLAVEOF`, `PSYNC`/`SYNC`, `REPLCONF` (`listening-port`, `ip-address`, `capa`, `ACK`, `GETACK`), `READONLY`/`READWRITE`, live `ROLE`, and full `# Replication` section in `INFO`.
  - Circular replication backlog (`ReplBacklog`, default 1 MB) with 1-based Valkey byte offsets, `replid` + `replid2` / `second_repl_offset` promotion history, and true zero-RDB partial resync (`+CONTINUE`).
  - Non-blocking reactor-driven `ReplicaLink` supporting both plaintext TCP and pure-Blood zero-FFI **TLS 1.3 encrypted replication** (`--tls-replication`, `--tls-ca-cert-file`, `--tls-ciphersuites`, `--tls-alpn`), plus Valkey diskless `$EOF:<marker>` and length-prefixed `$<len>` RDB sync.
  - Real blocking **`WAIT <numreplicas> <timeout>`** waking immediately on `REPLCONF ACK` quorum, coordinated **`FAILOVER [TO host port] [TIMEOUT ms] [ABORT]`**, and live **`MIGRATE`** (`COPY`, `REPLACE`, `AUTH`, `AUTH2`, `KEYS`, cross-DB).
- **Real Valkey 8.1 RDB Interop (`pkg/persist/rdb.blood`)**:
  - Added LZF string decompression, Intset, Listpack (Hash/Set/ZSet), Quicklist2 (List), and `FREQ`/`IDLE` RDB opcode decoding so `bloodkey` replicates live bidirectionally with real `valkey-server 8.1.0`.
- **Multi-Node Topology TUI (`app/bloodkey/dashboard.blood`)**:
  - Upgraded `bloodkey --tui` with live `PRIMARY`/`REPLICA` header badge and `TOPOLOGY` panel displaying replication offset, connected replica lag, upstream link status, and cluster summary.
- **Multi-Node & Valkey Interop Conformance Suite (`tools/conformance/multinode_suite.py`, `pkg/server/repl_tests.blood`)**:
  - Tests 3-node Primary + 2 Replicas (RDB sync, live stream, `ROLE`, `READONLY`, `WAIT`, `PSYNC` partial resync, promotion), coordinated `FAILOVER`, `MIGRATE`, encrypted TLS 1.3 replication, and bidirectional `valkey-server 8.1` ↔ `bloodkey` replication. Wired into GitHub Actions CI.

### Security
- **Replication Hardening**: Strict `REPLCONF ip-address` & `REPLICAOF`/`MIGRATE` hostname validation (preventing CRLF/comma `INFO` injection), admin ACL v2 gating on `REPLICAOF`/`PSYNC`/`FAILOVER`, protected `CONFIG SET tls-ca-cert-file`, 256 MB inbound RDB cap, and 10k key cap on `MIGRATE KEYS`.
- **Security Probes (`tools/conformance/security_probe.py`)**: Expanded from 48 to **51/51** passing probes.

## [0.6.0] — 2026-12-28

Pure-Blood, zero-FFI **TLS 1.3 (`rediss://`)** transport across both single-core and multi-core sharded reactors, plus deep security & performance hardening (**48/48** security probes, **45/45** `valkey-py` suites, **41/41** Blood tests, **2.48M ops/sec over TLS 1.3**, and **+36% `HSET`** / **5.00M `ZADD`** plaintext wins).

### Added
- **Pure-Blood Sans-IO TLS 1.3 Server (`pkg/server/tls_conn.blood`, `pkg/server/server.blood`, `pkg/server/sharded.blood`)**:
  - Built directly on Blood's zero-FFI `pkg/tls` (`tls.TlsServer`, `tls.ServerHandshake`, `tls.Session`) — no OpenSSL/FFI, no blocking threads, zero overhead on plaintext slots.
  - Supports simultaneous dual-port (`--port 6379 --tls-port 6380`) and TLS-only (`--port 0 --tls-port 6380`) modes across both `--shards 1` and multi-core `--shards N|auto` (parallel per-worker TLS handshakes & AEAD crypto).
  - Auto-extracts SubjectAltName `dNSName` entries from the leaf certificate via `tls.DerReader` for SNI matching with `fallback: Some(0)` for IP / non-SNI clients.
  - Full Pub/Sub, Blocking ops (`BLPOP`/`XREAD BLOCK`), `MONITOR`, Lua 5.1, and multi-record (>32 KB) pipelines over TLS 1.3.
- **Multi-Format TLS Config & `bloodkey-cli` TLS (`pkg/config/config.blood`, `app/bloodkey/main.blood`, `app/bloodkey-cli/main.blood`)**:
  - Added `tls_port`/`tls-port`, `tls_cert_file`/`tls-cert-file`, `tls_key_file`/`tls-key-file` across `.toml`, `.yaml`/`.yml`, `.json`, and `.conf`, plus `--tls-port`, `--tls-cert-file`, `--tls-key-file` CLI flags.
  - Added `--tls`, `--cacert <PATH>`, `--insecure`, and `-u`/`--uri <redis://|rediss://>` to `bloodkey-cli`.

### Security
- **TLS 1.3 Hardening (`pkg/server/tls_conn.blood`, `pkg/server/server.blood`, `pkg/server/sharded.blood`)**:
  - Structural plaintext-leak guard in `flush_slot_tx` ensuring TLS slots never transmit raw unencrypted bytes (all fan-out traffic encrypts via `ev.writable` → `flush_slot_io`).
  - Strict 256 KB pre-handshake `wire_rx` cap inside `recv_upto`, 10s handshake timeout sweep, 64-record per-wake decrypt budget, in-loop plaintext/ciphertext amplification caps, and immediate PEM private key byte zeroization after `TlsServer` construction.
- **Valkey Functions Hardening (`pkg/dispatch/function_cmds.blood`)**:
  - Capped functions per library at `256`, rejected duplicate function names within a single library, validated `FUNCTION RESTORE` mode tokens, and pre-validated the entire `BKFN0001` envelope before `FLUSH` so corrupt dumps never wipe existing libraries.
- **Security Probe Suite (`tools/conformance/security_probe.py`)**: Expanded from 41 to **48/48** passing probes (fail-fast bad PEM, plaintext/HTTP rejected on TLS port, malformed ClientHello, >256 KB pre-handshake TLS flood, protected `CONFIG SET tls-key-file`/`tls-cert-file`, duplicate/>256 `FUNCTION LOAD`, and atomic `FUNCTION RESTORE FLUSH`).

### Performance
- **Zero-Alloc Large-Hash `HSET`/`HGET` & `ZADD` (`pkg/store/fast_ops.blood`)**: Replaced `Key.from_slice` + `Map.insert` heap churn with raw FNV-1a `std.Map.find` + `with_value_mut` in-place overwrites on large hashes (`>16` fields) and sorted sets, boosting **`HSET` (`r=100k`) by +36%** (`2.16M → 2.95M ops/sec`, **2.03x** Valkey 1t) and **`ZADD` to 5.00M ops/sec** (**3.50x** Valkey 1t).
- **TLS 1.3 Record Buffering & Multi-Record Pipeline Drain**: Pre-sized TLS `wire_rx`/`wire_tx` buffers to full 16 KB TLS 1.3 records and added pending `wire_rx` drain on `has_pending_rx`, achieving **2.48M ops/sec `PING`**, **2.33M `SET`**, and **2.27M `GET`** over verified TLS 1.3 (faster than plaintext Valkey 8.1.0).

## [0.5.3] — 2026-12-27

Added live end-to-end compatibility testing against Blood's built-in `pkg/redis` client.

### Added
- **Live `pkg/redis` Integration Suite (`app/bloodkey/redis_compat_tests.blood`)**: Spins up `bloodkey` on ephemeral ports and exercises every typed `redis.Client` and `redis.Pipeline` method (`HELLO 3`, `CLIENT SETNAME`, `SELECT`, Strings/binary `set_bytes`/`SetOptions`/counters/`MSET`/`MGET`, Keys/TTL/`SCAN`, Hashes `HGETALL`, Lists, Sets `SMEMBERS`, Sorted Sets `ZRANGE WITHSCORES`, `WATCH`/`MULTI`/`EXEC` commit & conflict abort/`DISCARD`, Lua 5.1 `EVAL`, `exec_pipeline`/`exec_pipeline_ok`/`exec_pipeline_tape`, Pub/Sub `subscribe`/`publish`/`next_push`/`unsubscribe([])` wire barrier, `connect_url`, and `AUTH`/ACL v2 `NOPERM`) in both **RESP2** and **RESP3** (**39/39** Blood tests, `0` lint findings).

## [0.5.2] — 2026-12-27

**100% single-node Valkey 8.1 parity**: implements all 13 remaining single-node Valkey 8.1 commands (**`228 / 243` = 93.8% overall**, **13 command groups at 100%**), adding Valkey Functions (`FUNCTION`/`FCALL`/`FCALL_RO`), `PFDEBUG`/`PFSELFTEST`, `MOVE`, `ROLE`, `WAIT`, `WAITAOF`, `SHUTDOWN`, `LATENCY`, `COMMANDLOG`, and `LOLWUT`.

### Added
- **Valkey Functions (`pkg/dispatch/function_cmds.blood`, `scripting` 8/8 = 100%)**: Full `FUNCTION LOAD [REPLACE]`, `DELETE`, `LIST [LIBRARYNAME] [WITHCODE]`, `FLUSH`, `STATS`, `DUMP` (`BKFN` binary envelope), `RESTORE [FLUSH|APPEND|REPLACE]`, `FCALL`, and `FCALL_RO` on Blood's zero-FFI sandboxed Lua 5.1 engine with `#!lua name=<lib>` metadata validation, `redis.register_function`, `no-writes` flag enforcement, and ACL multi-key verification.
- **HyperLogLog Debug & Self-Test (`pkg/store/hll.blood`, `pkg/dispatch/hll_cmds.blood`, `hyperloglog` 5/5 = 100%)**: Added `PFDEBUG` (`ENCODING`, `TODENSE`, `GETREG`, `DECODE`) and `PFSELFTEST`.
- **Single-Node Server & Generic Commands (`pkg/dispatch/server_ext_cmds.blood`, `pkg/store/store.blood`, `pkg/server/persist_cmds.blood`, `pkg/server/server.blood`)**:
  - `MOVE key db` (cross-DB atomic move with `generic` at `28/29` = 97%, only multi-node `MIGRATE` remaining).
  - `ROLE`, `WAIT`, and `WAITAOF` (flushes AOF before replying `[1, 0]` when `appendonly` is enabled).
  - `SHUTDOWN [SAVE|NOSAVE|NOW|FORCE|ABORT]` gated by ACL v2 `@admin`/`@dangerous` permissions with optional final snapshot and graceful AOF flush.
  - `LATENCY` (`LATEST`, `HISTORY`, `RESET`, `DOCTOR`, `GRAPH`) with `CONFIG GET/SET latency-monitor-threshold`, `COMMANDLOG` (`GET`, `LEN`, `RESET`), and `LOLWUT`.
- **Verification & Security**:
  - Expanded adversarial security probes (`tools/conformance/security_probe.py`) from 36 to **41/41** (invalid `FUNCTION LOAD` shebang/engine/name/>1MB code, malformed `FUNCTION RESTORE` blobs, `FCALL_RO` write block, `FCALL` ACL multi-key enforcement, non-admin `SHUTDOWN` denial, `WAIT`/`WAITAOF` bounds, and contradictory `SHUTDOWN` flags).
  - Expanded Blood unit tests to **37/37** (`0` lint findings), `valkey-py` RESP2/RESP3 conformance suites to **43/43** (including `SHUTDOWN NOSAVE` graceful exit and `FUNCTION DUMP`/`RESTORE`/`FCALL`), and `sharded_suite.py` **4/4**.
  - Verified zero performance regression vs Valkey 8.1.0 (`11.10M ops/sec` `PING_INLINE` **4.74x** Valkey, `6.85M` `SET` hotkey **3.90x**, `5.96M` `GET r=100k` **2.73x**, `5.19M` `SET r=100k` **3.44x**).

## [0.5.1] — 2026-12-27

Post-`v0.5.0` deep security & performance hardening release across the full 215-command API surface.

### Security
- **ACL v2 multi-key, channel, blocking, & `EXEC` enforcement (`pkg/dispatch/acl.blood`, `pkg/dispatch/dispatch.blood`, `pkg/server/server.blood`)**:
  - Added full multi-key extraction (`acl_check_all_keys`) covering `MGET`, `MSET`/`MSETNX`, `DEL`/`UNLINK`/`EXISTS`/`TOUCH`, `RENAME`/`COPY`, `LMOVE`/`BLMOVE`/`BRPOPLPUSH`, `BLPOP`/`BRPOP`/`BZPOP*`/`BLMPOP`/`BZMPOP`, `SMOVE`/`SINTER*`/`SUNION*`/`SDIFF*`, `ZUNION*`/`ZINTER*`/`ZDIFF*`/`ZRANGESTORE`, `BITOP`, `PFCOUNT`/`PFMERGE`, `GEOSEARCHSTORE`, `XREAD`/`XREADGROUP`, `EVAL*`, and `WATCH`.
  - Added unified server-level ACL gate covering `MONITOR`, Pub/Sub (`&channel` pattern enforcement on `PUBLISH`/`SUBSCRIBE`/`PSUBSCRIBE`), blocking ops, and persistence commands, plus `EXEC`-time re-verification to prevent TOCTOU bypasses and a `1024` user cap on `ACL SETUSER`.
- **Lua 5.1 sandbox hardening (`pkg/dispatch/script_cmds.blood`)**: Replaced `EVAL_RO`/`EVALSHA_RO` denylist with a fail-closed read-only command allowlist (blocking `GETDEL`, `ACL`, `CONFIG`, `SCRIPT`, etc.), enforced `maxmemory` inside `redis.call`, capped script size at `1 MB` and cached scripts at `4096`, and guarded `numkeys` arithmetic against wrap.
- **Streams & Geospatial bounds (`pkg/server/blocking.blood`, `pkg/dispatch/stream_cmds.blood`, `pkg/dispatch/geo_cmds.blood`)**: Clamped `XREAD BLOCK` / `BLPOP` deadlines against `i64` overflow, guarded `XCLAIM IDLE` against `i64::MIN` subtraction traps, capped `XPENDING`/`XAUTOCLAIM` `COUNT <= 100_000`, and rejected `NaN`/`Inf` radius & box dimensions in `GEOSEARCH`/`GEORADIUS*`.
- **Security Probe Suite (`tools/conformance/security_probe.py`)**: Expanded from 28 to **36/36** passing adversarial probes.

### Performance
- **Zero-alloc inline small-hash buffer (`pkg/store/hash.blood`, `pkg/store/fast_ops.blood`)**: Added a Valkey-style inline `HashObj.small` (`<= 16` fields) buffer enabling zero-allocation in-place `HSET` overwrites and `HGET` lookups, pushing `HSET` (`-r 100000`) to **3.04M ops/sec** (**2.05x** Valkey 8.1.0), `PING_INLINE` to **11.60M ops/sec** (**4.94x** Valkey 8.1.0), `GET` (`r=100k`) to **6.50M ops/sec** (**2.80x** Valkey), and `SET` (`r=100k`) to **6.08M ops/sec** (**3.88x** Valkey).
- **Pre-compiled Lua 5.1 bytecode cache (`pkg/dispatch/meta.blood`, `pkg/dispatch/script_cmds.blood`)**: Cached compiled `lua.Chunk` objects in `RuntimeOptions.script_chunks` so `EVALSHA` executes directly via `vm.run_with_host` without re-lexing or re-parsing.

## [0.5.0] — 2026-12-27

Phase 5 release: Extended Valkey API Surface — **HyperLogLog**, **Geospatial (10/10, 100%)**, **Streams & Consumer Groups (15/15, 100%)**, **ACL v2**, and **Sandboxed Lua 5.1 Scripting** powered by Blood's first-party zero-FFI `lua` package, reaching **`215 / 243` (88.5%) top-level Valkey 8.1 parity** with **11 command groups at 100%**.

### Added
- **HyperLogLog (`pkg/store/hll.blood`, `pkg/dispatch/hll_cmds.blood`)**: Valkey-wire-compatible 12 KB `HYLL` dense 16,384 × 6-bit register storage (stored as `Value.String` for seamless RDB/BKDB/AOF/GET/SET interop), MurmurHash64A (seed `0xadc83b19`), cached cardinality header, and `PFADD`, `PFCOUNT`, `PFMERGE`.
- **Geospatial (`pkg/store/geo.blood`, `pkg/dispatch/geo_cmds.blood`)**: Complete **10/10 (100%)** Geospatial surface built on 52-bit interleaved WGS84 geohashes over `ZSetObj`, Haversine distance (`m`/`km`/`ft`/`mi`), 11-char Base32 `GEOHASH`, `GEOADD` (`NX`/`XX`/`CH`), `GEOPOS`, `GEODIST`, `GEOSEARCH`, `GEOSEARCHSTORE` (`FROMMEMBER`/`FROMLONLAT`, `BYRADIUS`/`BYBOX`, `ASC`/`DESC`, `COUNT`, `WITHCOORD`/`WITHDIST`/`WITHHASH`/`STOREDIST`), and `GEORADIUS*`.
- **Streams & Consumer Groups (`pkg/store/stream.blood`, `pkg/dispatch/stream_cmds.blood`, `pkg/server/blocking.blood`, `pkg/persist`)**: Complete **15/15 (100%)** Stream surface (`XADD` with `*`/`<ms>-*`/`NOMKSTREAM`/`MAXLEN`/`MINID`, `XLEN`, `XRANGE`, `XREVRANGE`, `XDEL`, `XTRIM`, `XSETID`, `XREAD` including blocking `XREAD BLOCK` woken by `XADD`, `XGROUP CREATE/DESTROY/SETID/CREATECONSUMER/DELCONSUMER`, `XREADGROUP` with PEL tracking & `NOACK`, `XACK`, `XPENDING` summary & extended range, `XCLAIM`, `XAUTOCLAIM`, `XINFO STREAM/GROUPS/CONSUMERS`), plus `Value.Stream` persistence across RDB, BKDB, and AOF.
- **ACL v2 (`pkg/dispatch/acl.blood`, `pkg/dispatch/crypto_hash.blood`, `pkg/dispatch/conn_cmds.blood`)**: Pure-Blood FIPS 180-4 SHA-256 & SHA-1, multi-user `AclUser` rules (`on`/`off`, `nopass`/`resetpass`, `>pass`/`<pass`/`#hash`/`!hash`, `+@cat`/`-@cat`, `+cmd`/`-cmd`, subcommand `+cmd|subcmd`, `~keypat`/`%R~`/`%W~`, `&chanpat`), `ACL WHOAMI/USERS/LIST/GETUSER/SETUSER/DELUSER/CAT/GENPASS/LOG/DRYRUN`, multi-user `AUTH user pass` & `HELLO 3 AUTH user pass`, and `NOPERM` enforcement with audit logging.
- **Sandboxed Lua 5.1 Scripting (`pkg/dispatch/script_cmds.blood`)**: Zero-FFI embedded Lua 5.1 via Blood's first-party `lua` package with hard step/depth/table/memory limits (`5M` steps, `16 MB` memory), `EVAL`, `EVAL_RO`, `EVALSHA`, `EVALSHA_RO`, `SCRIPT LOAD/EXISTS/FLUSH/DEBUG`, `KEYS`/`ARGV`, `redis.call`/`redis.pcall`/`redis.status_reply`/`redis.error_reply`/`redis.sha1hex` (plus Valkey 8 `server` alias), read-only write blocking, and ACL enforcement inside scripts.
- **Verification**: Expanded Blood workspace tests to **35/35** (`pkg/dispatch/v050_tests.blood`), `valkey-py` RESP2/RESP3 conformance suite to **38/38** (`tools/conformance/valkey_py_suite.py`), `28/28` security probes, `4/4` multi-core stress tests, and `0` workspace lint findings.

## [0.4.3] — 2026-12-27

Multi-core sharded reactor engine (`--shards N` / `--shards auto`), scaling multi-key workloads **2x over single-core** on Apple Silicon M2 and reaching **11.55M ops/sec** (`PING_INLINE`, **4.89x** Valkey 8.1.0 `--io-threads 4`) and **5.83M ops/sec** (`GET` on 100k random keys).

### Added
- **Multi-Core Sharded Reactor Engine (`pkg/server/sharded.blood`, `pkg/store/fast_index.blood`)**:
  - Opt-in `--shards <N|auto>` CLI flag and `shards` / `io-threads` config key across `.toml`, `.yml`/`.yaml`, `.json`, and `.conf` (default `1` preserves the lock-free single-threaded Valkey-exact reactor with zero overhead; `auto`/`0` uses `std.tasks.Tasks.width()`).
  - Dedicated non-blocking acceptor with round-robin FD handoff over per-worker `std.sys.Unix.pair_nonblocking()` wakeups (uniform connection balance on macOS, Linux, and Windows).
  - 64 lock-striped `std.sync.Mutex<store.Store>` buckets routed by `store.hash_key_bytes(key) & 63`, with lock-free `PING`/`PING_INLINE`, **64-command pipeline lock-coalescing** (consecutive same-bucket commands share one mutex acquisition), ascending-order deadlock-free multi-key/global ops (`MGET`, `MSET`, `DEL`, `UNLINK`, `EXISTS`, `DBSIZE`, `FLUSHDB`, `FLUSHALL`, `KEYS`, `INFO`), and worker-strided active TTL expiration.
- **Multi-Core Concurrency Suite (`tools/conformance/sharded_suite.py`)**: Verified 16-client cross-worker visibility, cross-bucket `MGET`/`MSET`/`DEL`/`KEYS`/`FLUSHDB`, 16-thread atomic pipelined `INCR` (`8000/8000` exact), and 12-thread concurrent Strings/Hashes/Lists/ZSets pipelines on `--shards 8`.

### Performance
- Measured with 4 parallel `valkey-benchmark` processes (`64` total conns, `P=64`, `16B` values, Apple M2):
  - `PING_INLINE`: **11.55M ops/sec** vs Valkey 8.1.0 `2.38M` (**4.86x** default, **4.89x** `--io-threads 4`).
  - `GET` (`-r 100000`): **5.83M ops/sec** (**1.94x** over `--shards 1`, **2.70x** Valkey 1t, **2.68x** Valkey `--io-threads 4`).
  - `SET` (`-r 100000`): **5.23M ops/sec** (**1.96x** over `--shards 1`, **3.44x** Valkey 1t, **3.70x** Valkey `--io-threads 4`).
  - `INCR` (`-r 100000`): **5.12M ops/sec** (**2.05x** over `--shards 1`, **2.45x** Valkey 1t, **2.16x** Valkey `--io-threads 4`).

## [0.4.2] — 2026-12-27

Single-core zero-allocation fast-path performance release, reaching **6.17M ops/sec** on a single core (**2.34x–3.46x faster than Valkey 8.1.0** on pipelined workloads with **2x–4.6x lower P99 latency**).

### Performance
- **Zero-allocation RESP span parser (`pkg/resp/fast_parse.blood`)**: Parses 1–8 argument RESP multibulk and unquoted inline commands into a stack-allocated `[Span; 8]` referencing `slot.rx` directly (zero `Vec<Bytes>` / `Bytes` / `str` heap allocations per command), preserving all bulk, multibulk, inline, and HTTP smuggling guards, with a packed `u64` ASCII-upper command tag helper (`pack_cmd_tag`).
- **Flat open-addressed `KeyIndex` (`pkg/store/fast_index.blood`, `pkg/store/store.blood`)**: Replaced `Database.index` with a linear-probing open-addressed table keyed directly by borrowed `[u8]` slices against `slots[idx].key`, eliminating per-lookup `Key` allocations and duplicate key storage.
- **Zero-alloc store & dispatch hot path (`pkg/store/fast_ops.blood`, `pkg/dispatch/fast_dispatch.blood`)**: Added `dispatch.try_execute_spans` using packed `u64` tag switching and borrowed `[u8]` store operations (`fast_get_into` direct TX encoding, in-place `Bytes` reuse in `fast_set_plain` & `fast_incr_by`, 1-probe `fast_hset_one` skipping empty field-expire maps, `fast_hget_into`, `fast_push_one`, `fast_zadd_one`) with clean fallback for `maxmemory`, `appendonly`, `SLOWLOG`, `MULTI`, `SUBSCRIBE`, and `MONITOR`.
- **Zero-memmove RX cursor & reactor syscall reductions (`pkg/server/server.blood`, `pkg/server/blocking.blood`)**: Added `slot.rx_off` read cursor (avoiding `memmove` on every command in a pipeline), short-read `recv_upto` break (halving `recv` syscalls per wake), cached per-tick `now_ms`, and idle/64-tick-gated `Signals.try_recv` polling.
- **Measured vs Valkey 8.1.0 (`valkey-benchmark`, Apple M2, 16B values, persistence off, median of 3 runs)**:
  - `c=50, P=64`: `SET` **6.02M vs 1.74M** (**3.46x**, p99 `0.423ms` vs `1.959ms`), `INCR` **6.17M vs 2.51M** (**2.46x**), `GET` **5.95M vs 2.48M** (**2.40x**, p99 `0.359ms` vs `1.431ms`), `LPUSH` **5.62M vs 1.68M** (**3.34x**), `ZADD` **4.55M vs 1.52M** (**2.98x**), `HSET` **4.24M vs 1.72M** (**2.46x**), `PING_INLINE` **5.21M vs 2.22M** (**2.34x**).
  - `c=50, P=16`: **2.29M–2.52M ops/sec** (**1.31x–2.19x** Valkey across all 7 commands; `HSET` improved **+101%** over `v0.4.0`).
  - `c=50, P=16, -r 100000` (100k random keys): **1.58M–1.97M ops/sec** (**1.20x–1.93x** Valkey across `SET`/`GET`/`INCR`/`HSET`).
  - `c=1, P=1` (single-client latency): **47.3k–48.2k ops/sec** (**1.02x–1.08x** Valkey, p99 `0.023ms` vs `0.031ms`).

## [0.4.1] — 2026-12-27

Security hardening release addressing all High and Medium findings from the internal adversarial security review.

### Security
- **Protected `dbfilename` & path-traversal guard (`pkg/config/config.blood`, `pkg/dispatch/conn_cmds.blood`)**: Blocked `CONFIG SET dbfilename` at runtime and rejected path separators, `..`, and control characters in `dbfilename`/`appendfilename` during config validation.
- **Pre-auth multibulk pre-allocation guard (`pkg/resp/resp.blood`)**: Bounded initial `Vec.with_capacity` in `parse_command` by remaining buffered bytes (`rem / 6 + 1`), preventing 10-byte `*1048576\r\n` packets from allocating ~32 MB before `AUTH`.
- **Overflow-safe TTL & `SCAN COUNT` arithmetic (`pkg/dispatch`, `pkg/server/persist_cmds.blood`, `pkg/store/store.blood`)**: Replaced unchecked `val * 1000` / `now_ms + val` across `EXPIRE`/`PEXPIRE`/`EXPIREAT`/`HEXPIRE`/`SET`/`GETEX`/`SETEX`/`PSETEX`/`RESTORE` with `checked_expire_at_ms` and clamped `SCAN COUNT` to `100_000`, eliminating remote `integer_overflow` traps.
- **Untrusted `RESTORE` / RDB / BKDB deserialization guards (`pkg/persist/rdb.blood`, `pkg/persist/bkdb.blood`)**: Bounded decoded collection counts and string lengths against remaining bytes (`val > buf.len() - pos`, no `u64` wrap) and capped initial pre-allocation to prevent multi-GB OOM via malicious valid-CRC64 `RESTORE` payloads.
- **Linear `O(N + M)` ReDoS-proof `glob_match` (`pkg/store/glob.blood`)**: Replaced recursive `*` backtracking with an iterative star-checkpoint matcher immune to exponential ReDoS in `KEYS`/`SCAN`/`PSUBSCRIBE`/`CONFIG GET`.
- **Quadratic DP OOM guard in `LCS` (`pkg/dispatch/bitmap_sort_cmds.blood`)**: Capped DP matrix to 16M cells (64 MB) with overflow-safe bounds check.
- **Client output buffer cap, `MULTI`/`WATCH` caps, `RESTORE` `maxmemory` check, & `HELLO SETNAME` validation**: Added 32 MB `CLIENT_OUTPUT_BUFFER_LIMIT` disconnecting stalled `SUBSCRIBE`/`MONITOR` readers, 10,000-entry caps on `MULTI` queues and `WATCH` lists, `maxmemory` enforcement in `RESTORE`, and control-char validation on `HELLO ... SETNAME`.
- **True O(1) OS-append AOF (`pkg/persist/persist.blood`)**: Switched `AofWriter.flush()` from full-file read-rewrite to `std.sys.Fs.open(..., .Append)` + `write_all` + `sync(.Ordered)`.
- **Regression Suite (`tools/conformance/security_probe.py`)**: Expanded from 20 to 28 security probes covering every finding above.

## [0.4.0] — 2026-12-27

Phase 4 release: dual-mode Persistence (interoperable Valkey RDB v11 + native fast `BKDB0001` snapshots + AOF & `BGREWRITEAOF`), `DUMP`/`RESTORE`, `maxmemory` eviction policies, hot-path reactor optimizations, and published benchmarks (`181 / 243` top-level Valkey 8.1 commands, 74.5% overall parity).

### Added
- **Dual-Mode Binary Snapshot Engine (`pkg/persist/rdb.blood`, `pkg/persist/bkdb.blood`, `pkg/persist/crc64.blood`)**:
  - **Valkey-compatible RDB v11** (`valkey_compat = true`, `snapshot_format = "rdb"`, default): standard `REDIS0011` binary encoding with Jones/Valkey CRC64 checksums (`0xe9c6d914c4b8d9ca` verified), interoperable across Strings, Lists, Sets, Hashes, and ZSet2 IEEE-754 scores.
  - **Native Fast `BKDB0001`** (`valkey_compat = false` / `--no-valkey-compat` or `snapshot_format = "bkdb"`): zero-varint-branching little-endian binary snapshots with CRC64 integrity that also preserve Valkey 8/9 per-field Hash TTLs (`HEXPIRE`/`HPEXPIRE`) losslessly.
  - Auto-detects RDB vs BKDB headers on startup; atomic `<file>.tmp` + rename writes; `SAVE`, `BGSAVE`, `LASTSAVE`, `DUMP`, and `RESTORE` (`REPLACE`, `ABSTTL`).
- **Append-Only File (`pkg/persist/aof.blood`)**: RESP2 mutation logging with `appendonly`, `appendfilename`, `appendfsync` (`always`/`everysec`/`no`), crash-safe startup replay, graceful shutdown flush, and atomic `BGREWRITEAOF` compaction.
- **`maxmemory` Eviction Policies (`pkg/store/evict.blood`)**: Approximate memory accounting and 8 Valkey eviction policies (`noeviction`, `allkeys-lru`, `volatile-lru`, `allkeys-lfu`, `volatile-lfu`, `allkeys-random`, `volatile-random`, `volatile-ttl`) exposed via `CONFIG GET/SET`, `INFO memory`, and CLI flags (`--maxmemory`, `--maxmemory-policy`).
- **Multi-Format Config & Examples**: Extended `.toml`, `.yml`/`.yaml`, `.json`, and `.conf` parsers plus `examples/bloodkey.{toml,yaml,json,conf}` for all persistence and eviction settings.

### Performance
- Collapsed 3 per-command `Clock.wall()` calls down to 1 single monotonic/wall timestamp read on the dispatch hot path.
- Added O(1) `active_monitors == 0` and `blocked_clients == 0` fast-path guards in `pkg/server` and raised `MAX_CMDS_PER_WAKE` to 256 for deeper pipeline draining.

## [0.3.0] — 2026-12-27

Phase 3 release: Pub/Sub (RESP2 + RESP3 push frames), Transactions (`MULTI`/`EXEC`/`DISCARD`/`WATCH`/`UNWATCH`), Blocking List/ZSet ops, `SLOWLOG`, `MONITOR`, `SIGHUP` live config reload, `bloodkey --tui` live dashboard, and `bloodkey-cli --bench` (`175 / 243` top-level commands, 100% parity across Connection, String, Hash, List, Set, Sorted Set, Bitmap, Pub/Sub, and Transactions).

### Added
- **Pub/Sub (`pkg/server/pubsub.blood`)**: Complete 9/9 Valkey Pub/Sub surface (`SUBSCRIBE`, `UNSUBSCRIBE`, `PSUBSCRIBE`, `PUNSUBSCRIBE`, `PUBLISH`, `PUBSUB CHANNELS/NUMSUB/NUMPAT`, plus sharded `SSUBSCRIBE`/`SUNSUBSCRIBE`/`SPUBLISH`), native RESP3 push frames (`>`), and subscriber-mode command restriction.
- **Transactions (`pkg/dispatch/txn_cmds.blood`, `pkg/store/store.blood`)**: Complete 5/5 Valkey transaction surface (`MULTI`, `EXEC`, `DISCARD`, `WATCH`, `UNWATCH`) with ABA-proof per-key version + flush-epoch CAS checks and `EXECABORT` syntax/arity validation.
- **Blocking List & Sorted Set Operations (`pkg/server/blocking.blood`)**: `BLPOP`, `BRPOP`, `BLMOVE`, `BRPOPLPUSH`, `BLMPOP`, `BZPOPMIN`, `BZPOPMAX`, `BZMPOP` with FIFO waiter queues, immediate wake-on-write, and tight poll-deadline expiration (bringing both `list` 22/22 and `sorted_set` 35/35 to 100%).
- **Observability & Live Reload (`pkg/server/server.blood`, `app/bloodkey/dashboard.blood`)**: `SLOWLOG GET/LEN/RESET`, `MONITOR` live command streaming (redacting `AUTH`/`HELLO`), graceful `SIGINT`/`SIGTERM` shutdown, `SIGHUP` live configuration reload, and interactive `bloodkey --tui` terminal dashboard built on Blood's `pkg/tui` + `pkg/redis` (ops/sec sparkline, hit rate, connected clients, keyspace, and live slowlog feed).
- **Built-in Benchmark (`app/bloodkey-cli/bench.blood`)**: `bloodkey-cli --bench` multi-client non-blocking `Poll` pipelined benchmark (`-c`, `-P`, `--requests`, `-d`, `-t`) reporting ops/sec and P50/P95/P99 latency.

## [0.2.0] — 2026-12-27

Phase 2 release: full Valkey core data structures (`151 / 243` top-level commands, 100% parity across Connection, String, Hash, Set, and Bitmap groups).

### Added
- **Hashes + Valkey 8/9 per-field TTL (`pkg/store/hash.blood`, `pkg/dispatch/hash_cmds.blood`)**: Complete 16/16 Valkey 8.1 Hash command surface (`HSET`, `HGET`, `HDEL`, `HEXISTS`, `HLEN`, `HGETALL`, `HKEYS`, `HVALS`, `HMGET`, `HMSET`, `HSETNX`, `HINCRBY`, `HINCRBYFLOAT`, `HSTRLEN`, `HSCAN`, `HRANDFIELD`) plus Valkey 8/9 field-level expiration (`HEXPIRE`, `HPEXPIRE`, `HEXPIREAT`, `HPEXPIREAT`, `HTTL`, `HPTTL`, `HEXPIRETIME`, `HPEXPIRETIME`, `HPERSIST`).
- **Lists (`pkg/store/list.blood`, `pkg/dispatch/list_cmds.blood`)**: `std.VecDeque`-backed doubly-ended lists (`LPUSH`, `RPUSH`, `LPUSHX`, `RPUSHX`, `LPOP`, `RPOP`, `LLEN`, `LRANGE`, `LINDEX`, `LSET`, `LTRIM`, `LREM`, `LINSERT`, `LPOS`, `LMOVE`, `RPOPLPUSH`, `LMPOP`).
- **Sets (`pkg/store/set.blood`, `pkg/dispatch/set_cmds.blood`)**: Complete 17/17 Valkey Set command surface (`SADD`, `SREM`, `SISMEMBER`, `SMISMEMBER`, `SMEMBERS`, `SCARD`, `SPOP`, `SRANDMEMBER`, `SMOVE`, `SINTER`, `SINTERCARD`, `SINTERSTORE`, `SUNION`, `SUNIONSTORE`, `SDIFF`, `SDIFFSTORE`, `SSCAN`).
- **Skip-List Sorted Sets (`pkg/store/zset.blood`, `pkg/dispatch/zset_cmds.blood`)**: Arena-backed 32-level skip list + dictionary (`ZADD` with `NX`/`XX`/`GT`/`LT`/`CH`/`INCR`, `ZREM`, `ZSCORE`, `ZMSCORE`, `ZCARD`, `ZCOUNT`, `ZINCRBY`, `ZRANK`/`ZREVRANK` with `WITHSCORE`, `ZRANGE`/`ZRANGESTORE`/`ZREVRANGE`, `ZRANGEBYSCORE`/`ZREVRANGEBYSCORE`, `ZRANGEBYLEX`/`ZREVRANGEBYLEX`, `ZLEXCOUNT`, `ZPOPMIN`/`ZPOPMAX`, `ZMPOP`, `ZREMRANGEBYRANK`/`SCORE`/`LEX`, `ZUNION`/`ZINTER`/`ZDIFF` + `*STORE` + `ZINTERCARD`, `ZSCAN`, `ZRANDMEMBER`).
- **Bitmaps, `BITFIELD`, `SORT`, `LCS`, & `MEMORY USAGE` (`pkg/store/bitmap.blood`, `pkg/store/sort.blood`, `pkg/dispatch/bitmap_sort_cmds.blood`)**: Complete 7/7 Bitmap commands (`SETBIT`, `GETBIT`, `BITCOUNT`, `BITPOS`, `BITOP`, `BITFIELD`/`BITFIELD_RO` with `WRAP`/`SAT`/`FAIL`), full `SORT`/`SORT_RO` (`BY`, `GET`, `ALPHA`, `DESC`, `LIMIT`, `STORE`, `key->field`), full `LCS` (`LEN`, `IDX`, `MINMATCHLEN`, `WITHMATCHLEN`), and `MEMORY USAGE`.
- **Conformance (`tools/conformance/valkey_py_suite.py`)**: Added MIT `valkey-py` RESP2 + RESP3 conformance suite (14/14 passing) alongside Valkey 8.1.0 Tcl suites (`unit/bitfield` 18/18, `unit/type/zset` 96/97 non-blocking, `unit/type/string` 83/85) and `security_probe.py` (20/20).

### Security
- Guarded `SRANDMEMBER`, `HRANDFIELD`, and `ZRANDMEMBER` against `i64::MIN` negation overflow and unbounded negative-count allocation.

## [0.1.0] — 2026-12-27

Initial public release built and verified on **Blood `0.0.25`** under the **MIT License**.

### Added
- **`pkg/resp`**: Pure (`caps: []`) streaming RESP2 + RESP3 + inline wire parser and encoder with `proto-max-bulk-len`, multibulk, inline-length, and nesting-depth limits, plus immediate fatal disconnect on cross-protocol HTTP `POST` / `Host:` smuggling attempts.
- **`pkg/config`**: Multi-format configuration loader auto-dispatched by filename extension (`.toml` default, `.yml`/`.yaml`, `.json`, and `.conf` `valkey.conf` subset with byte-size suffixes) plus CLI overrides and zero-config defaults.
- **`pkg/store` & `pkg/dispatch`**: Multi-DB binary-safe in-memory store with passive + active millisecond TTL expiration, Valkey glob matcher, constant-time `AUTH`, `HELLO 2/3` negotiation, and 58 top-level Valkey 8.1 commands across Connection (100%), Strings (95%, including Valkey 8.1 `SET ... IFEQ`), Keys/Expiry (72%), and Server/Introspection.
- **`pkg/server`, `app/bloodkey`, & `app/bloodkey-cli`**: Single-threaded `std.sys.Poll` (kqueue/epoll) non-blocking server with full command pipelining, plus `bloodkey-cli` (one-shot & interactive REPL) built directly on Blood's official `pkg/redis`.
- **Conformance & CI**: Out-of-tree Valkey 8.1.0 BSD-3 Tcl conformance runner (`tools/conformance/run_valkey_tcl.sh`), `src/commands/*.json` parity report generator (`CONFORMANCE.md`), 20-probe RESP/CVE security suite (`tools/conformance/security_probe.py`), and GitHub Actions CI, Release, and Blood toolchain-bump workflows.
