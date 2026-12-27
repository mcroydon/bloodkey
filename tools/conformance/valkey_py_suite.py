#!/usr/bin/env python3
"""MIT-licensed valkey-py RESP2 & RESP3 conformance suite against bloodkey."""
import socket
import subprocess
import sys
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

    check("Strings + LCS", test_strings)
    check("Hashes + Valkey 8/9 HEXPIRE", test_hashes_and_hexpire)
    check("Lists", test_lists)
    check("Sets", test_sets)
    check("Sorted Sets (Skip List)", test_zsets)
    check("Bitmaps, BITFIELD & SORT", test_bitmaps_and_sort)
    check("Pipelining & TTL", test_pipeline_and_ttl)
    client.close()
    return results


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
