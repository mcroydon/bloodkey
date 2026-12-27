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

## v0.5.0 — Extended Valkey API Surface ✅ (Current)
- **HyperLogLog**: `PFADD`, `PFCOUNT`, `PFMERGE` (Valkey-wire-compatible 12 KB `HYLL` dense register encoding)
- **Geospatial (10/10, 100%)**: `GEOADD`, `GEOPOS`, `GEODIST`, `GEOHASH`, `GEOSEARCH`, `GEOSEARCHSTORE`, `GEORADIUS*`
- **Streams & Consumer Groups (15/15, 100%)**: `XADD`, `XLEN`, `XRANGE`, `XREVRANGE`, `XDEL`, `XTRIM`, `XSETID`, `XREAD` (incl. `BLOCK`), `XGROUP`, `XREADGROUP`, `XACK`, `XPENDING`, `XCLAIM`, `XAUTOCLAIM`, `XINFO` + RDB/BKDB/AOF persistence
- **ACL v2**: Multi-user `AUTH`/`HELLO`, `ACL SETUSER/DELUSER/GETUSER/LIST/USERS/WHOAMI/CAT/GENPASS/LOG/DRYRUN`, subcommand `+cmd|subcmd`, SHA-256 password hashing, and audit log
- **Sandboxed Lua 5.1 Scripting**: `EVAL`, `EVAL_RO`, `EVALSHA`, `EVALSHA_RO`, `SCRIPT LOAD/EXISTS/FLUSH/DEBUG`, `redis.call`/`pcall`/`sha1hex`, `KEYS`/`ARGV` via Blood's first-party zero-FFI `lua` package

## v0.5.x+ — Deep Security & Performance Audit + Launch
- Adversarial security audit covering Streams, ACL v2, and Lua 5.1 sandboxing
- Next-round performance optimizations (zero-alloc small-hash overwrites, multi-core `HSET` scaling, Lua VM reuse/caching)
- Optional TLS (`tls.io`), Valkey Cluster slot routing, and Functions (`FUNCTION LOAD`/`FCALL`)
