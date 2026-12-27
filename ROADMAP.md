# bloodkey Roadmap

`bloodkey` targets full **Valkey 8.x** single-node API parity across clean, testable milestones.

## v0.1.0 — Foundation, RESP2/3, Multi-Format Config, Core Strings & Keys (Current)
- Zero-alloc streaming RESP2 + RESP3 + inline wire parser & encoder (`pkg/resp`)
- Security & protocol hardening (bulk-length caps, depth limits, cross-protocol HTTP rejection, constant-time `AUTH`)
- Multi-format configuration auto-dispatched by extension (`.toml`, `.yml`/`.yaml`, `.json`, `.conf`) + CLI overrides
- Single-threaded `Poll` (kqueue/epoll) non-blocking server (`pkg/server`) with pipelining
- Multi-DB keyspace, passive + active millisecond TTL expiration
- Connection/Server/Introspection (`PING`, `ECHO`, `HELLO 2/3`, `QUIT`, `RESET`, `AUTH`, `SELECT`, `CLIENT`, `COMMAND`, `INFO`, `DBSIZE`, `FLUSHDB`, `FLUSHALL`, `TIME`, `CONFIG GET/SET`, `SWAPDB`)
- Full Strings & Keys command surface (`SET` with `EX`/`PX`/`EXAT`/`PXAT`/`NX`/`XX`/`KEEPTTL`/`GET`/`IFEQ`, `GET`, `MGET`/`MSET`/`MSETNX`, `INCR`/`DECR`/`INCRBY`/`DECRBY`/`INCRBYFLOAT`, `APPEND`/`STRLEN`/`GETRANGE`/`SETRANGE`, `DEL`/`UNLINK`/`EXISTS`/`TYPE`/`EXPIRE`/`TTL`/`PTTL`/`PERSIST`/`KEYS`/`SCAN`/`RENAME`/`COPY`/`RANDOMKEY`/`TOUCH`)
- Reusable `pkg/client` + `bloodkey-cli`
- Out-of-tree Valkey Tcl conformance harness + `valkey-py` RESP2/3 runner + security/CVE wire probes

## v0.2.0 — Core Data Structures
- Hashes (`HSET`, `HGET`, `HGETALL`, `HDEL`, `HINCRBY`, `HSCAN`, plus Valkey 8/9 field-level `HEXPIRE`/`HTTL`)
- Lists (`LPUSH`/`RPUSH`, `LPOP`/`RPOP`, `LRANGE`, `LINDEX`, `LSET`, `LREM`, `LTRIM`, `LINSERT`, `LPOS`, `LMOVE`)
- Sets (`SADD`, `SREM`, `SMEMBERS`, `SISMEMBER`, `SCARD`, `SPOP`, `SRANDMEMBER`, `SINTER`/`SUNION`/`SDIFF`, `SSCAN`)
- Sorted Sets (Skip list + hash index: `ZADD`, `ZRANGE`, `ZRANK`, `ZSCORE`, `ZINCRBY`, `ZPOPMIN`/`MAX`, `ZUNION`/`ZINTER`/`ZDIFF`, `ZSCAN`)
- Bitmaps & Sort (`SETBIT`, `GETBIT`, `BITCOUNT`, `BITPOS`, `BITOP`, `BITFIELD`, `SORT`)

## v0.3.0 — Pub/Sub, Transactions, Blocking Ops & Live TUI
- Pub/Sub (`PUBLISH`, `SUBSCRIBE`, `PSUBSCRIBE`, `PUBSUB`, RESP3 push frames `>`)
- Transactions (`MULTI`, `EXEC`, `DISCARD`, `WATCH`, `UNWATCH`)
- Blocking ops (`BLPOP`, `BRPOP`, `BLMOVE`, `BZPOPMIN`, `BZPOPMAX`, `BLMPOP`, `BZMPOP`)
- `SLOWLOG`, `MONITOR`, `SIGHUP` hot config reload, live `pkg/tui` dashboard (`bloodkey --tui`), and `bloodkey-cli --bench`

## v0.4.0 — Persistence, Memory Eviction & Performance
- AOF persistence (`appendonly`, `appendfsync`, replay, `BGREWRITEAOF`)
- RDB binary snapshots (`SAVE`, `BGSAVE`, `LASTSAVE`, CRC64)
- `maxmemory` accounting & eviction policies (`allkeys-lru`, `volatile-lru`, `allkeys-lfu`, `volatile-lfu`, `volatile-ttl`, `allkeys-random`)
- Hot-path profiling & published benchmarks

## v0.5.0+ — Extended Valkey API Surface
- Streams & Consumer Groups (`XADD`, `XRANGE`, `XREAD`, `XGROUP`, `XREADGROUP`, `XACK`)
- HyperLogLog (`PFADD`, `PFCOUNT`, `PFMERGE`)
- Geospatial (`GEOADD`, `GEOPOS`, `GEODIST`, `GEOHASH`, `GEOSEARCH`)
- ACL v2 (`ACL SETUSER/LIST/USERS/CAT/LOG/WHOAMI`)
- Optional Lua scripting (`EVAL`, `EVALSHA`, `SCRIPT`) via Blood `pkg/lua`
