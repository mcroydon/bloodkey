# Valkey API Conformance Matrix

Auto-generated against upstream `valkey-io/valkey` `src/commands/*.json` (fetched out-of-tree).

**Overall top-level command coverage:** `58 / 243` (23.9%)

| Command Group | Implemented | Total | Coverage | Implemented Commands |
| :--- | :---: | :---: | :---: | :--- |
| `bitmap` | 0 | 7 | 0% | — |
| `cluster` | 0 | 4 | 0% | — |
| `connection` | 8 | 8 | 100% | `AUTH`, `CLIENT`, `ECHO`, `HELLO`, `PING`, `QUIT`, `RESET`, `SELECT` |
| `generic` | 21 | 29 | 72% | `COPY`, `DEL`, `EXISTS`, `EXPIRE`, `EXPIREAT`, `EXPIRETIME`, `KEYS`, `OBJECT`, `PERSIST`, `PEXPIRE`, `PEXPIREAT`, `PEXPIRETIME`, `PTTL`, `RANDOMKEY`, `RENAME`, `RENAMENX`, `SCAN`, `TOUCH`, `TTL`, `TYPE`, `UNLINK` |
| `geo` | 0 | 10 | 0% | — |
| `hash` | 0 | 16 | 0% | — |
| `hyperloglog` | 0 | 5 | 0% | — |
| `list` | 0 | 22 | 0% | — |
| `pubsub` | 0 | 9 | 0% | — |
| `scripting` | 0 | 8 | 0% | — |
| `sentinel` | 0 | 1 | 0% | — |
| `server` | 8 | 30 | 27% | `COMMAND`, `CONFIG`, `DBSIZE`, `FLUSHALL`, `FLUSHDB`, `INFO`, `SWAPDB`, `TIME` |
| `set` | 0 | 17 | 0% | — |
| `sorted_set` | 0 | 35 | 0% | — |
| `stream` | 0 | 15 | 0% | — |
| `string` | 21 | 22 | 95% | `APPEND`, `DECR`, `DECRBY`, `GET`, `GETDEL`, `GETEX`, `GETRANGE`, `GETSET`, `INCR`, `INCRBY`, `INCRBYFLOAT`, `MGET`, `MSET`, `MSETNX`, `PSETEX`, `SET`, `SETEX`, `SETNX`, `SETRANGE`, `STRLEN`, `SUBSTR` |
| `transactions` | 0 | 5 | 0% | — |
