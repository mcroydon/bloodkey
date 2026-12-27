#!/usr/bin/env python3
"""Multi-core sharded correctness & concurrency stress suite for bloodkey (--shards N)."""
import concurrent.futures
import socket
import subprocess
import sys
import time
import valkey


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_port(port: int, timeout: float = 5.0) -> None:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"port {port} did not open")


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: sharded_suite.py <bloodkey-binary>")
        return 2
    binary = sys.argv[1]
    port = free_port()
    proc = subprocess.Popen(
        [binary, "--bind", "127.0.0.1", "--port", str(port), "--shards", "8"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    passed = 0
    failed = 0

    def check(name: str, fn):
        nonlocal passed, failed
        try:
            fn()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as e:
            print(f"  FAIL  {name}: {e}")
            failed += 1

    try:
        wait_port(port)
        time.sleep(0.1)

        def test_info_shards():
            r = valkey.Valkey(host="127.0.0.1", port=port, decode_responses=True)
            info = r.info()
            assert str(info.get("bloodkey_shards")) == "8", f"unexpected info: {info}"
            assert str(info.get("bloodkey_buckets")) == "64", f"unexpected buckets: {info}"
            assert r.ping() is True
            r.close()

        def test_cross_worker_visibility():
            # 16 separate connections (round-robined across all 8 shards)
            clients = [valkey.Valkey(host="127.0.0.1", port=port, decode_responses=True) for _ in range(16)]
            try:
                for i in range(400):
                    clients[i % 16].set(f"k:{i}", f"val:{i}")
                # Read every key from a DIFFERENT connection/worker!
                for i in range(400):
                    got = clients[(i + 5) % 16].get(f"k:{i}")
                    assert got == f"val:{i}", f"k:{i}: expected val:{i}, got {got}"
                assert clients[0].dbsize() == 400
                # Cross-bucket MGET/MSET/DEL/EXISTS/KEYS
                clients[1].mset({"m:1": "a", "m:2": "b", "m:3": "c"})
                assert clients[7].mget(["m:1", "m:2", "m:3", "m:missing"]) == ["a", "b", "c", None]
                assert clients[3].exists("m:1", "m:2", "m:missing") == 2
                keys = clients[4].keys("m:*")
                assert sorted(keys) == ["m:1", "m:2", "m:3"], f"keys={keys}"
                assert clients[5].delete("m:1", "m:2", "m:3") == 3
                assert clients[6].dbsize() == 400
                clients[2].flushdb()
                assert clients[0].dbsize() == 0
            finally:
                for c in clients:
                    c.close()

        def test_atomic_concurrent_incr():
            # 16 threads x 500 pipelined INCRs on ONE hot counter == 8000 exact!
            def worker(tid: int):
                c = valkey.Valkey(host="127.0.0.1", port=port, decode_responses=True)
                try:
                    for batch in range(10):
                        p = c.pipeline(transaction=False)
                        for _ in range(50):
                            p.incr("shared:hot:counter")
                        res = p.execute()
                        assert len(res) == 50
                finally:
                    c.close()

            with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
                futs = [ex.submit(worker, i) for i in range(16)]
                for f in futs:
                    f.result()

            c = valkey.Valkey(host="127.0.0.1", port=port, decode_responses=True)
            val = int(c.get("shared:hot:counter"))
            assert val == 8000, f"expected 8000, got {val}"
            c.close()

        def test_concurrent_multi_key_types():
            def worker(tid: int):
                c = valkey.Valkey(host="127.0.0.1", port=port, decode_responses=True)
                try:
                    p = c.pipeline(transaction=False)
                    for j in range(100):
                        p.set(f"str:{tid}:{j}", f"v{j}")
                        p.hset(f"hash:{tid}", f"f{j}", f"hv{j}")
                        p.lpush(f"list:{tid}", f"lv{j}")
                        p.zadd(f"zset:{tid}", {f"m{j}": float(j)})
                    p.execute()
                    assert c.get(f"str:{tid}:42") == "v42"
                    assert c.hget(f"hash:{tid}", "f42") == "hv42"
                    assert c.llen(f"list:{tid}") == 100
                    assert c.zcard(f"zset:{tid}") == 100
                finally:
                    c.close()

            with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
                futs = [ex.submit(worker, i) for i in range(12)]
                for f in futs:
                    f.result()

        check("INFO reports 8 shards / 64 buckets + PING", test_info_shards)
        check("16-client cross-worker visibility + MGET/MSET/DEL/KEYS/FLUSHDB", test_cross_worker_visibility)
        check("16-thread atomic concurrent pipelined INCR (8000/8000 exact)", test_atomic_concurrent_incr)
        check("12-thread concurrent Strings/Hashes/Lists/ZSets pipelines", test_concurrent_multi_key_types)

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

    print(f"\nSharded multi-core suite summary: {passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
