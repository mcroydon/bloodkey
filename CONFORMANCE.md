# Valkey API Conformance Matrix

Auto-generated against upstream `valkey-io/valkey` `src/commands/*.json` (fetched out-of-tree).

**Overall top-level command coverage:** `151 / 243` (62.1%)

| Command Group | Implemented | Total | Coverage | Implemented Commands |
| :--- | :---: | :---: | :---: | :--- |
| `bitmap` | 7 | 7 | 100% | `BITCOUNT`, `BITFIELD`, `BITFIELD_RO`, `BITOP`, `BITPOS`, `GETBIT`, `SETBIT` |
| `cluster` | 0 | 4 | 0% | — |
| `connection` | 8 | 8 | 100% | `AUTH`, `CLIENT`, `ECHO`, `HELLO`, `PING`, `QUIT`, `RESET`, `SELECT` |
| `generic` | 23 | 29 | 79% | `COPY`, `DEL`, `EXISTS`, `EXPIRE`, `EXPIREAT`, `EXPIRETIME`, `KEYS`, `OBJECT`, `PERSIST`, `PEXPIRE`, `PEXPIREAT`, `PEXPIRETIME`, `PTTL`, `RANDOMKEY`, `RENAME`, `RENAMENX`, `SCAN`, `SORT`, `SORT_RO`, `TOUCH`, `TTL`, `TYPE`, `UNLINK` |
| `geo` | 0 | 10 | 0% | — |
| `hash` | 16 | 16 | 100% | `HDEL`, `HEXISTS`, `HGET`, `HGETALL`, `HINCRBY`, `HINCRBYFLOAT`, `HKEYS`, `HLEN`, `HMGET`, `HMSET`, `HRANDFIELD`, `HSCAN`, `HSET`, `HSETNX`, `HSTRLEN`, `HVALS` |
| `hyperloglog` | 0 | 5 | 0% | — |
| `list` | 17 | 22 | 77% | `LINDEX`, `LINSERT`, `LLEN`, `LMOVE`, `LMPOP`, `LPOP`, `LPOS`, `LPUSH`, `LPUSHX`, `LRANGE`, `LREM`, `LSET`, `LTRIM`, `RPOP`, `RPOPLPUSH`, `RPUSH`, `RPUSHX` |
| `pubsub` | 0 | 9 | 0% | — |
| `scripting` | 0 | 8 | 0% | — |
| `sentinel` | 0 | 1 | 0% | — |
| `server` | 9 | 30 | 30% | `COMMAND`, `CONFIG`, `DBSIZE`, `FLUSHALL`, `FLUSHDB`, `INFO`, `MEMORY`, `SWAPDB`, `TIME` |
| `set` | 17 | 17 | 100% | `SADD`, `SCARD`, `SDIFF`, `SDIFFSTORE`, `SINTER`, `SINTERCARD`, `SINTERSTORE`, `SISMEMBER`, `SMEMBERS`, `SMISMEMBER`, `SMOVE`, `SPOP`, `SRANDMEMBER`, `SREM`, `SSCAN`, `SUNION`, `SUNIONSTORE` |
| `sorted_set` | 32 | 35 | 91% | `ZADD`, `ZCARD`, `ZCOUNT`, `ZDIFF`, `ZDIFFSTORE`, `ZINCRBY`, `ZINTER`, `ZINTERCARD`, `ZINTERSTORE`, `ZLEXCOUNT`, `ZMPOP`, `ZMSCORE`, `ZPOPMAX`, `ZPOPMIN`, `ZRANDMEMBER`, `ZRANGE`, `ZRANGEBYLEX`, `ZRANGEBYSCORE`, `ZRANGESTORE`, `ZRANK`, `ZREM`, `ZREMRANGEBYLEX`, `ZREMRANGEBYRANK`, `ZREMRANGEBYSCORE`, `ZREVRANGE`, `ZREVRANGEBYLEX`, `ZREVRANGEBYSCORE`, `ZREVRANK`, `ZSCAN`, `ZSCORE`, `ZUNION`, `ZUNIONSTORE` |
| `stream` | 0 | 15 | 0% | — |
| `string` | 22 | 22 | 100% | `APPEND`, `DECR`, `DECRBY`, `GET`, `GETDEL`, `GETEX`, `GETRANGE`, `GETSET`, `INCR`, `INCRBY`, `INCRBYFLOAT`, `LCS`, `MGET`, `MSET`, `MSETNX`, `PSETEX`, `SET`, `SETEX`, `SETNX`, `SETRANGE`, `STRLEN`, `SUBSTR` |
| `transactions` | 0 | 5 | 0% | — |
