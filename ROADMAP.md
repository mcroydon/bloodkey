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

## v0.4.0 — Persistence, Memory Eviction & Performance ✅ (Current)
- Dual snapshot engine (`pkg/persist`): interoperable **Valkey RDB v11** (`valkey_compat = true`, Jones CRC64) AND native fast **`BKDB0001`** (`--no-valkey-compat` / `snapshot_format = "bkdb"`, zero-varint LE framing preserving Valkey 8/9 per-field Hash TTLs)
- Append-Only File (`appendonly`, `appendfsync`, startup replay, atomic `BGREWRITEAOF`)
- `SAVE`, `BGSAVE`, `LASTSAVE`, `DUMP`, and `RESTORE` (`REPLACE`/`ABSTTL`, CRC64 verified)
- `maxmemory` byte accounting & 8 eviction policies (`noeviction`, `allkeys-lru`, `volatile-lru`, `allkeys-lfu`, `volatile-lfu`, `allkeys-random`, `volatile-random`, `volatile-ttl`)
- Hot-path profiling & published `bloodkey-cli --bench` throughput/latency benchmarks

## v0.5.0+ — Extended Valkey API Surface
- Streams & Consumer Groups (`XADD`, `XRANGE`, `XREAD`, `XGROUP`, `XREADGROUP`, `XACK`)
- HyperLogLog (`PFADD`, `PFCOUNT`, `PFMERGE`)
- Geospatial (`GEOADD`, `GEOPOS`, `GEODIST`, `GEOHASH`, `GEOSEARCH`)
- ACL v2 (`ACL SETUSER/LIST/USERS/CAT/LOG/WHOAMI`)
- Optional Lua scripting (`EVAL`, `EVALSHA`, `SCRIPT`) via Blood `pkg/lua`
