# Changelog

All notable changes to `bloodkey` are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## [Unreleased]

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
