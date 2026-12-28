#!/usr/bin/env python3
"""MIT-licensed valkey-py RESP2 & RESP3 conformance suite against bloodkey."""
import os
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time

import valkey


def wait_port(port: int, timeout: float = 3.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"bloodkey did not start on port {port}")


def run_suite_for_protocol(port: int, protocol: int) -> list[tuple[str, bool, str]]:
    results: list[tuple[str, bool, str]] = []
    client = valkey.Valkey(host="127.0.0.1", port=port, protocol=protocol, decode_responses=True)

    def check(name: str, fn) -> None:
        try:
            fn()
            results.append((f"RESP{protocol} {name}", True, ""))
        except Exception as exc:
            results.append((f"RESP{protocol} {name}", False, repr(exc)))

    client.flushall()

    def test_strings() -> None:
        assert client.ping() is True
        assert client.set("s:k", "hello") is True
        assert client.get("s:k") == "hello"
        assert client.append("s:k", " world") == 11
        assert client.getrange("s:k", 0, 4) == "hello"
        assert client.setrange("s:k", 6, "blood") == 11
        assert client.get("s:k") == "hello blood"
        assert client.incr("s:n") == 1
        assert client.incrby("s:n", 41) == 42
        assert client.decr("s:n") == 41
        assert abs(float(client.incrbyfloat("s:f", 1.5)) - 1.5) < 1e-9
        assert client.mset({"s:a": "1", "s:b": "2"}) is True
        assert client.mget(["s:a", "s:b", "s:missing"]) == ["1", "2", None]
        assert client.getdel("s:a") == "1"
        assert client.get("s:a") is None
        client.set("lcs:1", "ohmytext")
        client.set("lcs:2", "mynewtext")
        assert client.execute_command("LCS", "lcs:1", "lcs:2") == "mytext"
        assert client.execute_command("LCS", "lcs:1", "lcs:2", "LEN") == 6

    def test_hashes_and_hexpire() -> None:
        assert client.hset("h:u1", mapping={"name": "matt", "score": "10"}) == 2
        assert client.hget("h:u1", "name") == "matt"
        assert client.hmget("h:u1", ["name", "score", "missing"]) == ["matt", "10", None]
        assert client.hincrby("h:u1", "score", 5) == 15
        assert abs(float(client.hincrbyfloat("h:u1", "pi", 3.14)) - 3.14) < 1e-6
        assert client.hlen("h:u1") == 3
        assert client.hexists("h:u1", "name") is True
        all_map = client.hgetall("h:u1")
        assert all_map["name"] == "matt" and all_map["score"] == "15"
        # Valkey 8/9 per-field TTL
        assert client.execute_command("HPEXPIRE", "h:u1", 120, "FIELDS", 1, "name") == [1]
        ttl = client.execute_command("HPTTL", "h:u1", "FIELDS", 1, "name")[0]
        assert 0 < ttl <= 120
        time.sleep(0.18)
        assert client.hget("h:u1", "name") is None
        assert client.hget("h:u1", "score") == "15"
        assert client.hdel("h:u1", "score") == 1

    def test_lists() -> None:
        assert client.rpush("l:q", "a", "b", "c") == 3
        assert client.lpush("l:q", "0") == 4
        assert client.lrange("l:q", 0, -1) == ["0", "a", "b", "c"]
        assert client.lindex("l:q", 2) == "b"
        assert client.lset("l:q", 2, "B") is True
        assert client.linsert("l:q", "BEFORE", "B", "x") == 5
        assert client.lpop("l:q") == "0"
        assert client.rpop("l:q") == "c"
        assert client.lmove("l:q", "l:dst", "LEFT", "RIGHT") == "a"
        assert client.lrange("l:dst", 0, -1) == ["a"]
        assert client.ltrim("l:q", 0, 0) is True
        assert client.llen("l:q") == 1

    def test_sets() -> None:
        assert client.sadd("set:1", "a", "b", "c") == 3
        assert client.sadd("set:2", "b", "c", "d") == 3
        assert client.scard("set:1") == 3
        assert client.sismember("set:1", "b") in (True, 1)
        assert client.smismember("set:1", ["a", "z", "c"]) in ([1, 0, 1], [True, False, True])
        assert set(client.sinter("set:1", "set:2")) == {"b", "c"}
        assert set(client.sunion("set:1", "set:2")) == {"a", "b", "c", "d"}
        assert set(client.sdiff("set:1", "set:2")) == {"a"}
        assert client.sintercard(2, ["set:1", "set:2"]) == 2
        assert client.sinterstore("set:out", "set:1", "set:2") == 2
        assert client.srem("set:out", "b") == 1
        assert client.spop("set:out") == "c"

    def test_zsets() -> None:
        assert client.zadd("z:lb", {"alice": 100, "bob": 250, "carol": 200, "dave": 50}) == 4
        assert client.zcard("z:lb") == 4
        assert client.zscore("z:lb", "bob") == 250.0
        assert client.zrank("z:lb", "alice") == 1
        assert client.zrevrank("z:lb", "bob") == 0
        assert client.zrange("z:lb", 0, -1) == ["dave", "alice", "carol", "bob"]
        assert [tuple(x) for x in client.zrevrange("z:lb", 0, 1, withscores=True)] == [("bob", 250.0), ("carol", 200.0)]
        assert client.zrangebyscore("z:lb", 100, 200) == ["alice", "carol"]
        assert client.zincrby("z:lb", 75.5, "alice") == 175.5
        assert [tuple(x) for x in client.zpopmin("z:lb", 1)] == [("dave", 50.0)]
        assert [tuple(x) for x in client.zpopmax("z:lb", 1)] == [("bob", 250.0)]
        client.zadd("z:other", {"alice": 10, "eve": 300})
        assert client.zunionstore("z:u", ["z:lb", "z:other"]) == 3
        assert client.zscore("z:u", "alice") == 185.5
        assert client.zinterstore("z:i", ["z:lb", "z:other"]) == 1

    def test_bitmaps_and_sort() -> None:
        assert client.setbit("bm:k", 7, 1) == 0
        assert client.setbit("bm:k", 15, 1) == 0
        assert client.getbit("bm:k", 7) == 1
        assert client.bitcount("bm:k") == 2
        assert client.bitpos("bm:k", 1) == 7
        bf = client.bitfield("bm:bf")
        bf.set("u8", 0, 200).incrby("u8", 0, 100, overflow="SAT").get("u8", 0)
        assert bf.execute() == [0, 255, 255]
        client.rpush("sort:nums", "30", "5", "100", "2")
        assert client.sort("sort:nums") == ["2", "5", "30", "100"]
        assert client.sort("sort:nums", desc=True, start=1, num=2) == ["30", "5"]
        assert client.sort("sort:nums", alpha=True) == ["100", "2", "30", "5"]
        assert client.sort("sort:nums", store="sort:out") == 4
        assert client.lrange("sort:out", 0, -1) == ["2", "5", "30", "100"]

    def test_pipeline_and_ttl() -> None:
        pipe = client.pipeline(transaction=False)
        for i in range(50):
            pipe.set(f"p:{i}", str(i))
        for i in range(50):
            pipe.get(f"p:{i}")
        res = pipe.execute()
        assert res[:50] == [True] * 50
        assert res[50:] == [str(i) for i in range(50)]
        client.set("ttl:k", "v", px=150)
        assert 0 < client.pttl("ttl:k") <= 150
        time.sleep(0.2)
        assert client.get("ttl:k") is None

    def test_transactions() -> None:
        client.set("tx:bal", "100")
        pipe = client.pipeline(transaction=True)
        pipe.incrby("tx:bal", 25)
        pipe.get("tx:bal")
        assert pipe.execute() == [125, "125"]
        # WATCH optimistic CAS abort on concurrent write
        other = valkey.Valkey(host="127.0.0.1", port=port, protocol=protocol, decode_responses=True)
        try:
            with client.pipeline() as wp:
                wp.watch("tx:bal")
                other.set("tx:bal", "999")
                wp.multi()
                wp.incr("tx:bal")
                aborted = False
                try:
                    wp.execute()
                except valkey.WatchError:
                    aborted = True
                assert aborted
        finally:
            other.close()
        assert client.get("tx:bal") == "999"

    def test_pubsub() -> None:
        ps = client.pubsub()
        ps.subscribe("news:blood")
        ps.psubscribe("events:*")
        # Drain subscribe acks
        time.sleep(0.05)
        pub = valkey.Valkey(host="127.0.0.1", port=port, protocol=protocol, decode_responses=True)
        try:
            assert pub.publish("news:blood", "hello-pubsub") == 1
            assert pub.publish("events:login", "matt") == 1
            assert "news:blood" in pub.pubsub_channels()
            assert pub.pubsub_numpat() >= 1
        finally:
            pub.close()
        got = []
        deadline = time.time() + 1.5
        while len(got) < 2 and time.time() < deadline:
            msg = ps.get_message(timeout=0.1)
            if msg and msg.get("type") in ("message", "pmessage"):
                got.append((msg["type"], msg["channel"], msg["data"]))
        ps.close()
        assert ("message", "news:blood", "hello-pubsub") in got
        assert ("pmessage", "events:login", "matt") in got

    def test_blocking_ops() -> None:
        client.delete("blk:q", "blk:z")
        # Immediate timeout on empty key
        assert client.blpop(["blk:q"], timeout=0.05) is None
        # Live wake-up from another connection
        def producer() -> None:
            time.sleep(0.06)
            p = valkey.Valkey(host="127.0.0.1", port=port, protocol=protocol, decode_responses=True)
            try:
                p.rpush("blk:q", "job-42")
                time.sleep(0.04)
                p.zadd("blk:z", {"urgent": 1.0})
            finally:
                p.close()

        t = threading.Thread(target=producer, daemon=True)
        t.start()
        res_l = client.blpop(["blk:q"], timeout=2)
        assert tuple(res_l) == ("blk:q", "job-42")
        res_z = client.bzpopmin(["blk:z"], timeout=2)
        assert res_z[0] == "blk:z" and res_z[1] == "urgent" and float(res_z[2]) == 1.0
        t.join(timeout=2.0)

    def test_slowlog_and_monitor() -> None:
        client.config_set("slowlog-log-slower-than", "0")
        client.slowlog_reset()
        client.set("sl:k", "v")
        entries = client.slowlog_get(5)
        assert len(entries) >= 1
        client.config_set("slowlog-log-slower-than", "10000")
        # MONITOR live capture over raw socket
        with socket.create_connection(("127.0.0.1", port), timeout=1.0) as ms:
            ms.sendall(b"*1\r\n$7\r\nMONITOR\r\n")
            assert ms.recv(64).startswith(b"+OK\r\n")
            client.set("mon:key", "monval")
            ms.settimeout(1.0)
            captured = ms.recv(1024)
            assert b'"mon:key"' in captured and b'"monval"' in captured

    def test_dump_restore_and_eviction() -> None:
        client.set("dr:src", "binary-val")
        blob = client.dump("dr:src")
        assert blob is not None and len(blob) >= 11
        client.restore("dr:dst", 5000, blob, replace=True)
        assert client.get("dr:dst") == "binary-val"
        assert 0 < client.pttl("dr:dst") <= 5000
        # Eviction: noeviction raises OutOfMemoryError, allkeys-lru evicts cleanly
        try:
            client.config_set("maxmemory", "1024")
            client.config_set("maxmemory-policy", "noeviction")
            oom_hit = False
            try:
                for i in range(40):
                    client.set(f"oom:{i}", "A" * 200)
            except (valkey.OutOfMemoryError, valkey.ResponseError) as e:
                if isinstance(e, valkey.OutOfMemoryError) or "OOM" in str(e) or "maxmemory" in str(e):
                    oom_hit = True
            assert oom_hit
            client.config_set("maxmemory-policy", "allkeys-lru")
            client.set("evict:ok", "B" * 200)
            info = client.info("stats")
            assert int(info["evicted_keys"]) > 0
        finally:
            client.config_set("maxmemory", "0")
            client.config_set("maxmemory-policy", "noeviction")

    def test_hyperloglog():
        client.flushdb()
        assert client.pfadd("hll:a", "u1", "u2", "u3") == 1
        assert client.pfadd("hll:a", "u1", "u2") == 0
        assert client.pfcount("hll:a") == 3
        assert client.pfadd("hll:b", "u3", "u4", "u5") == 1
        assert client.pfcount("hll:a", "hll:b") == 5
        assert client.pfmerge("hll:m", "hll:a", "hll:b") is True
        assert client.pfcount("hll:m") == 5

    def test_geospatial():
        client.flushdb()
        assert client.geoadd("geo:it", (13.361389, 38.115556, "Palermo", 15.087269, 37.502669, "Catania")) == 2
        dist = client.geodist("geo:it", "Palermo", "Catania", unit="km")
        assert 165.0 < float(dist) < 167.5
        pos = client.geopos("geo:it", "Palermo", "Missing")
        assert pos[0] is not None and pos[1] is None
        gh = client.geohash("geo:it", "Palermo", "Catania")
        assert gh[0].startswith("sqc8b49rny") and gh[1].startswith("sqdtr74hyu")
        res = client.geosearch("geo:it", longitude=15, latitude=37, radius=200, unit="km", sort="ASC")
        assert res == ["Catania", "Palermo"]
        stored = client.geosearchstore("geo:out", "geo:it", longitude=15, latitude=37, radius=200, unit="km")
        assert stored == 2

    def test_streams_and_groups():
        client.flushdb()
        id1 = client.xadd("s:events", {"a": "1"}, id="1000-1")
        id2 = client.xadd("s:events", {"a": "2"}, id="1000-2")
        assert id1 == "1000-1" and id2 == "1000-2"
        assert client.xlen("s:events") == 2
        rng = client.xrange("s:events", "-", "+")
        assert len(rng) == 2 and rng[0][0] == "1000-1"
        assert client.xgroup_create("s:events", "workers", id="0") is True
        got = client.xreadgroup("workers", "w1", {"s:events": ">"}, count=2)
        assert got
        pend = client.xpending("s:events", "workers")
        assert pend["pending"] == 2
        assert client.xack("s:events", "workers", "1000-1") == 1
        # Blocking XREAD woken by another connection's XADD
        blk_res = []
        def do_xread_block():
            c2 = valkey.Valkey(host="127.0.0.1", port=port, protocol=protocol, decode_responses=True)
            try:
                blk_res.append(c2.xread({"s:blk": "$"}, block=2000))
            finally:
                c2.close()
        t = threading.Thread(target=do_xread_block)
        t.start()
        time.sleep(0.08)
        client.xadd("s:blk", {"msg": "wake"})
        t.join(timeout=3.0)
        assert blk_res and blk_res[0]

    def test_acl_v2():
        assert client.acl_whoami() == "default"
        assert client.acl_setuser("bob", enabled=True, passwords=["+s3cr3t"], keys=["~bob:*"], commands=["+get", "+set", "+ping", "+acl|whoami"]) is True
        bob = valkey.Valkey(host="127.0.0.1", port=port, username="bob", password="s3cr3t", protocol=protocol, decode_responses=True)
        try:
            assert bob.acl_whoami() == "bob"
            assert bob.set("bob:k1", "ok") is True
            assert bob.get("bob:k1") == "ok"
            denied_key = False
            try:
                bob.set("other:k1", "nope")
            except valkey.ResponseError as e:
                denied_key = "NOPERM" in str(e) or "no permissions" in str(e)
            assert denied_key
            denied_sub = False
            try:
                bob.acl_users()
            except valkey.ResponseError as e:
                denied_sub = "NOPERM" in str(e) or "no permissions" in str(e)
            assert denied_sub
        finally:
            bob.close()
        assert client.acl_deluser("bob") == 1

    def test_lua_scripting():
        client.flushdb()
        res = client.eval(
            "redis.call('SET', KEYS[1], ARGV[1]); return { redis.call('GET', KEYS[1]), tonumber(ARGV[2]) * 2 }",
            1, "lua:key", "blood", "21",
        )
        assert res == ["blood", 42]
        sha = client.script_load("return redis.call('INCR', KEYS[1])")
        assert len(sha) == 40
        assert client.script_exists(sha, "0" * 40) == [True, False]
        assert client.evalsha(sha, 1, "lua:cnt") == 1
        assert client.evalsha(sha, 1, "lua:cnt") == 2
        ro_err = False
        try:
            client.eval_ro("return redis.call('SET', 'ro:k', '1')", 0)
        except valkey.ResponseError:
            ro_err = True
        assert ro_err

    def test_valkey_functions():
        client.flushdb()
        client.execute_command("FUNCTION", "FLUSH")
        lib = (
            "#!lua name=bklib\n"
            "redis.register_function('bk_put', function(keys, args) "
            "redis.call('SET', keys[1], args[1]); return redis.call('GET', keys[1]) end)\n"
            "redis.register_function{function_name='bk_ro', callback=function(keys, args) "
            "return redis.call('GET', keys[1]) end, flags={'no-writes'}}"
        )
        assert client.execute_command("FUNCTION", "LOAD", lib) == "bklib"
        assert client.execute_command("FCALL", "bk_put", 1, "fn:k", "v99") == "v99"
        assert client.execute_command("FCALL_RO", "bk_ro", 1, "fn:k") == "v99"
        ro_fail = False
        try:
            client.execute_command("FCALL_RO", "bk_put", 1, "fn:k", "bad")
        except valkey.ResponseError:
            ro_fail = True
        assert ro_fail
        raw_c = valkey.Valkey(host="127.0.0.1", port=port, protocol=protocol, decode_responses=False)
        try:
            blob = raw_c.execute_command("FUNCTION", "DUMP")
            assert isinstance(blob, (bytes, bytearray)) and blob.startswith(b"BKFN")
            assert raw_c.execute_command("FUNCTION", "FLUSH") in (b"OK", True)
            assert raw_c.execute_command("FUNCTION", "RESTORE", blob) in (b"OK", True)
        finally:
            raw_c.close()
        assert client.execute_command("FCALL_RO", "bk_ro", 1, "fn:k") == "v99"
        assert client.execute_command("FUNCTION", "DELETE", "bklib") in ("OK", True)

    def test_single_node_server_ext():
        client.select(0)
        client.flushall()
        client.set("move:k", "hello")
        assert client.move("move:k", 2) is True
        assert client.get("move:k") is None
        client.select(2)
        assert client.get("move:k") == "hello"
        client.select(0)
        role = client.role()
        assert role[0] == "master" and role[1] == 0
        assert client.wait(0, 0) == 0
        assert client.execute_command("WAITAOF", 0, 0, 0) == [0, 0]
        client.pfadd("pfd:k", "x", "y")
        assert client.execute_command("PFDEBUG", "ENCODING", "pfd:k") == "dense"
        assert client.execute_command("PFSELFTEST") in ("OK", True)
        assert client.execute_command("LATENCY", "LATEST") == []
        assert "latency" in str(client.execute_command("LATENCY", "DOCTOR")).lower()
        assert client.execute_command("COMMANDLOG", "LEN", "SLOW") >= 0
        assert "bloodkey" in str(client.execute_command("LOLWUT")).lower()

    check("Strings + LCS", test_strings)
    check("Hashes + Valkey 8/9 HEXPIRE", test_hashes_and_hexpire)
    check("Lists", test_lists)
    check("Sets", test_sets)
    check("Sorted Sets (Skip List)", test_zsets)
    check("Bitmaps, BITFIELD & SORT", test_bitmaps_and_sort)
    check("Pipelining & TTL", test_pipeline_and_ttl)
    check("Transactions (MULTI/EXEC/WATCH)", test_transactions)
    check("Pub/Sub (SUBSCRIBE/PSUBSCRIBE/PUBLISH)", test_pubsub)
    check("Blocking Ops (BLPOP/BZPOPMIN)", test_blocking_ops)
    check("SLOWLOG & MONITOR", test_slowlog_and_monitor)
    check("DUMP/RESTORE & maxmemory eviction", test_dump_restore_and_eviction)
    check("HyperLogLog (PFADD/PFCOUNT/PFMERGE)", test_hyperloglog)
    check("Geospatial (GEOADD/GEODIST/GEOHASH/GEOSEARCH)", test_geospatial)
    check("Streams & Consumer Groups (incl. XREAD BLOCK)", test_streams_and_groups)
    check("ACL v2 (SETUSER/AUTH/NOPERM/DELUSER)", test_acl_v2)
    check("Lua 5.1 Scripting (EVAL/EVALSHA/EVAL_RO/SCRIPT)", test_lua_scripting)
    check("Valkey Functions (FUNCTION LOAD/DUMP/RESTORE/FCALL/FCALL_RO)", test_valkey_functions)
    check("Tier 1 Server/Generic (MOVE/ROLE/WAIT/WAITAOF/LATENCY/COMMANDLOG/PFDEBUG/LOLWUT)", test_single_node_server_ext)
    client.close()
    return results


def test_persistence_modes(binary: str) -> list[tuple[str, bool, str]]:
    out: list[tuple[str, bool, str]] = []
    # 1. Valkey-compatible RDB v11 restart round-trip
    for mode_name, extra_flags, expected_file, expected_magic in [
        ("Persistence: Valkey RDB v11 (valkey_compat=true)", ["--snapshot-format", "rdb"], "dump.rdb", b"REDIS0011"),
        ("Persistence: Native BKDB0001 (--no-valkey-compat)", ["--no-valkey-compat"], "dump.bkdb", b"BKDB0001"),
    ]:
        port = 16586
        tmpdir = tempfile.mkdtemp(prefix="bk_persist_")
        try:
            p1 = subprocess.Popen([binary, "--port", str(port), "--dir", tmpdir] + extra_flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                wait_port(port)
                c1 = valkey.Valkey(host="127.0.0.1", port=port, protocol=2, decode_responses=True)
                c1.set("p:str", "survived", px=60000)
                c1.rpush("p:list", "x", "y")
                c1.sadd("p:set", "m1", "m2")
                c1.hset("p:hash", mapping={"f1": "v1", "f2": "v2"})
                c1.execute_command("HPEXPIRE", "p:hash", 60000, "FIELDS", 1, "f1")
                c1.zadd("p:zset", {"alice": 42.5, "bob": 99.0})
                assert c1.save() is True
                assert c1.lastsave() is not None
                c1.close()
            finally:
                p1.terminate()
                p1.wait(timeout=2.0)

            snap_path = os.path.join(tmpdir, expected_file)
            with open(snap_path, "rb") as sf:
                hdr = sf.read(len(expected_magic))
            assert hdr == expected_magic, f"expected {expected_magic!r}, got {hdr!r}"

            p2 = subprocess.Popen([binary, "--port", str(port), "--dir", tmpdir] + extra_flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                wait_port(port)
                c2 = valkey.Valkey(host="127.0.0.1", port=port, protocol=2, decode_responses=True)
                assert c2.get("p:str") == "survived"
                assert c2.pttl("p:str") > 1000
                assert c2.lrange("p:list", 0, -1) == ["x", "y"]
                assert set(c2.smembers("p:set")) == {"m1", "m2"}
                assert c2.hgetall("p:hash") == {"f1": "v1", "f2": "v2"}
                assert c2.zscore("p:zset", "alice") == 42.5
                if expected_magic == b"BKDB0001":
                    fttl = c2.execute_command("HPTTL", "p:hash", "FIELDS", 1, "f1")[0]
                    assert fttl > 1000, f"expected BKDB per-field TTL preserved, got {fttl}"
                c2.close()
            finally:
                p2.terminate()
                p2.wait(timeout=2.0)
            out.append((mode_name, True, ""))
        except Exception as exc:
            out.append((mode_name, False, repr(exc)))
        finally:
            for fn in os.listdir(tmpdir):
                try:
                    os.unlink(os.path.join(tmpdir, fn))
                except OSError:
                    pass
            try:
                os.rmdir(tmpdir)
            except OSError:
                pass

    # 2. AOF append + BGREWRITEAOF + restart replay
    port = 16587
    tmpdir = tempfile.mkdtemp(prefix="bk_aof_")
    try:
        p1 = subprocess.Popen([binary, "--port", str(port), "--dir", tmpdir, "--appendonly"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            wait_port(port)
            c1 = valkey.Valkey(host="127.0.0.1", port=port, protocol=2, decode_responses=True)
            c1.config_set("appendfsync", "always")
            c1.set("aof:k", "v1")
            c1.set("aof:k", "v2")
            c1.rpush("aof:l", "1", "2", "3")
            c1.bgrewriteaof()
            c1.close()
        finally:
            p1.terminate()
            p1.wait(timeout=2.0)

        p2 = subprocess.Popen([binary, "--port", str(port), "--dir", tmpdir, "--appendonly"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            wait_port(port)
            c2 = valkey.Valkey(host="127.0.0.1", port=port, protocol=2, decode_responses=True)
            assert c2.get("aof:k") == "v2"
            assert c2.lrange("aof:l", 0, -1) == ["1", "2", "3"]
            c2.close()
        finally:
            p2.terminate()
            p2.wait(timeout=2.0)
        out.append(("Persistence: AOF + BGREWRITEAOF restart replay", True, ""))
    except Exception as exc:
        out.append(("Persistence: AOF + BGREWRITEAOF restart replay", False, repr(exc)))
    finally:
        for fn in os.listdir(tmpdir):
            try:
                os.unlink(os.path.join(tmpdir, fn))
            except OSError:
                pass
        try:
            os.rmdir(tmpdir)
        except OSError:
            pass
    return out


def test_sighup_reload(binary: str) -> tuple[str, bool, str]:
    port = 16585
    with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as tf:
        cfg_path = tf.name
        tf.write(f'bind = "127.0.0.1"\nport = {port}\ntimeout = 0\n')
    proc = subprocess.Popen([binary, "-c", cfg_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_port(port)
        c = valkey.Valkey(host="127.0.0.1", port=port, protocol=2, decode_responses=True)
        try:
            assert c.config_get("timeout")["timeout"] == "0"
            with open(cfg_path, "w", encoding="utf-8") as f:
                f.write(f'bind = "127.0.0.1"\nport = {port}\ntimeout = 123\n')
            proc.send_signal(signal.SIGHUP)
            time.sleep(0.15)
            assert c.config_get("timeout")["timeout"] == "123"
            return ("SIGHUP live config reload", True, "")
        finally:
            c.close()
    except Exception as exc:
        return ("SIGHUP live config reload", False, repr(exc))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            proc.kill()
        try:
            os.unlink(cfg_path)
        except OSError:
            pass


def test_shutdown_graceful(binary: str) -> tuple[str, bool, str]:
    port = 16588
    proc = subprocess.Popen([binary, "--port", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_port(port)
        c = valkey.Valkey(host="127.0.0.1", port=port, protocol=2, decode_responses=True)
        try:
            assert c.ping() is True
            try:
                c.shutdown(save=False, nosave=True)
            except Exception:
                pass
        finally:
            c.close()
        rc = proc.wait(timeout=2.0)
        return ("SHUTDOWN NOSAVE graceful exit", rc == 0, f"rc={rc}")
    except Exception as exc:
        return ("SHUTDOWN NOSAVE graceful exit", False, repr(exc))
    finally:
        if proc.poll() is None:
            proc.kill()


def make_ephemeral_tls_certs(tmpdir: str) -> tuple[str, str, str]:
    """Generate a throwaway ECDSA P-256 CA + leaf cert (SAN DNS:localhost, IP:127.0.0.1) via openssl."""
    ca_key = os.path.join(tmpdir, "ca.key")
    ca_crt = os.path.join(tmpdir, "ca.crt")
    srv_key = os.path.join(tmpdir, "srv.key")
    srv_csr = os.path.join(tmpdir, "srv.csr")
    srv_crt = os.path.join(tmpdir, "srv.crt")
    ca_cfg = os.path.join(tmpdir, "ca.cnf")
    ext_cfg = os.path.join(tmpdir, "ext.cnf")
    with open(ca_cfg, "w", encoding="utf-8") as f:
        f.write(
            "[req]\n"
            "distinguished_name=dn\n"
            "x509_extensions=v3_ca\n"
            "prompt=no\n"
            "[dn]\n"
            "CN=bloodkey-test-ca\n"
            "[v3_ca]\n"
            "basicConstraints=critical,CA:TRUE\n"
            "keyUsage=critical,keyCertSign,cRLSign\n"
            "subjectKeyIdentifier=hash\n"
        )
    with open(ext_cfg, "w", encoding="utf-8") as f:
        f.write(
            "basicConstraints=CA:FALSE\n"
            "keyUsage=critical,digitalSignature\n"
            "extendedKeyUsage=serverAuth\n"
            "subjectKeyIdentifier=hash\n"
            "authorityKeyIdentifier=keyid,issuer\n"
            "subjectAltName=DNS:localhost,IP:127.0.0.1\n"
        )
    subprocess.check_call(
        [
            "openssl", "req", "-x509", "-newkey", "ec",
            "-pkeyopt", "ec_paramgen_curve:prime256v1",
            "-pkeyopt", "ec_param_enc:named_curve",
            "-sha256", "-nodes", "-keyout", ca_key, "-out", ca_crt, "-days", "2",
            "-config", ca_cfg,
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    subprocess.check_call(
        [
            "openssl", "req", "-newkey", "ec",
            "-pkeyopt", "ec_paramgen_curve:prime256v1",
            "-pkeyopt", "ec_param_enc:named_curve",
            "-sha256", "-nodes", "-keyout", srv_key, "-out", srv_csr,
            "-config", ca_cfg, "-subj", "/CN=localhost",
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    subprocess.check_call(
        [
            "openssl", "x509", "-req", "-sha256", "-in", srv_csr, "-CA", ca_crt, "-CAkey", ca_key,
            "-CAcreateserial", "-out", srv_crt, "-days", "2", "-extfile", ext_cfg,
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return ca_crt, srv_crt, srv_key


def test_tls_13_modes(binary: str) -> list[tuple[str, bool, str]]:
    out: list[tuple[str, bool, str]] = []
    tmpdir = tempfile.mkdtemp(prefix="bk_tls_")
    try:
        ca_crt, srv_crt, srv_key = make_ephemeral_tls_certs(tmpdir)
        for label, shards_flag, tls_port, plain_port in [
            ("TLS 1.3 (single-core, RESP2 + RESP3, VerifyFull + Pub/Sub + Lua)", ["--shards", "1"], 16589, 16590),
            ("TLS 1.3 (multi-core --shards 4, RESP2 + RESP3, VerifyFull)", ["--shards", "4"], 16591, 0),
        ]:
            cmd = [
                binary,
                "--port", str(plain_port),
                "--tls-port", str(tls_port),
                "--tls-cert-file", srv_crt,
                "--tls-key-file", srv_key,
            ] + shards_flag
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                wait_port(tls_port)
                for proto in (2, 3):
                    c = valkey.Valkey(
                        host="localhost",
                        port=tls_port,
                        protocol=proto,
                        decode_responses=True,
                        ssl=True,
                        ssl_ca_certs=ca_crt,
                        ssl_cert_reqs="required",
                        ssl_check_hostname=True,
                    )
                    try:
                        assert c.ping() is True
                        c.set(f"tls:p{proto}", "encrypted-ok")
                        assert c.get(f"tls:p{proto}") == "encrypted-ok"
                        pipe = c.pipeline()
                        for k in range(32):
                            pipe.incr(f"tls:cnt:{proto}")
                        res = pipe.execute()
                        assert res[-1] == 32
                        # Large payload (> 2 TLS records = 40 KB) to exercise multi-record seal/open
                        big = "B" * 40_000
                        c.set("tls:big", big)
                        assert c.get("tls:big") == big
                        if shards_flag == ["--shards", "1"]:
                            assert c.eval("return redis.call('GET', KEYS[1])", 1, f"tls:p{proto}") == "encrypted-ok"
                            sub_c = valkey.Valkey(
                                host="localhost",
                                port=tls_port,
                                protocol=proto,
                                decode_responses=True,
                                ssl=True,
                                ssl_ca_certs=ca_crt,
                                ssl_cert_reqs="required",
                                ssl_check_hostname=True,
                            )
                            try:
                                ps = sub_c.pubsub()
                                ps.subscribe("tls:ch")
                                _ = ps.get_message(timeout=1.0)
                                assert c.publish("tls:ch", "secret-msg") == 1
                                msg = ps.get_message(timeout=1.0)
                                assert msg is not None and msg["data"] == "secret-msg"
                                ps.close()
                            finally:
                                sub_c.close()
                    finally:
                        c.close()
                # Also verify dual-port plaintext works alongside TLS when plain_port > 0
                if plain_port > 0:
                    cp = valkey.Valkey(host="127.0.0.1", port=plain_port, protocol=3, decode_responses=True)
                    try:
                        assert cp.get("tls:p3") == "encrypted-ok"
                    finally:
                        cp.close()
                # Also verify bloodkey-cli --tls --cacert against live TLS 1.3 server
                cli_bin = os.path.join(os.path.dirname(binary), "bloodkey-cli")
                if os.path.exists(cli_bin):
                    cli_out = subprocess.check_output(
                        [cli_bin, "--tls", "--cacert", ca_crt, "-h", "localhost", "-p", str(tls_port), "PING"],
                        stderr=subprocess.STDOUT, timeout=5.0,
                    )
                    assert b"PONG" in cli_out, f"unexpected bloodkey-cli TLS output: {cli_out!r}"
                out.append((label, True, ""))
            except Exception as exc:
                out.append((label, False, repr(exc)))
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
    finally:
        for fn in os.listdir(tmpdir):
            try:
                os.unlink(os.path.join(tmpdir, fn))
            except OSError:
                pass
        try:
            os.rmdir(tmpdir)
        except OSError:
            pass
    return out


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: valkey_py_suite.py <bloodkey-bin>")
        return 2
    binary = sys.argv[1]
    port = 16583
    proc = subprocess.Popen([binary, "--port", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_port(port)
        all_results = []
        for proto in (2, 3):
            all_results.extend(run_suite_for_protocol(port, proto))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            proc.kill()
    all_results.append(test_sighup_reload(binary))
    all_results.append(test_shutdown_graceful(binary))
    all_results.extend(test_persistence_modes(binary))
    all_results.extend(test_tls_13_modes(binary))

    passed = 0
    failed = 0
    for name, ok, detail in all_results:
        if ok:
            passed += 1
            print(f"  PASS  {name}")
        else:
            failed += 1
            print(f"  FAIL  {name}: {detail}")
    print(f"\nvalkey-py RESP2/RESP3 conformance summary: {passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
