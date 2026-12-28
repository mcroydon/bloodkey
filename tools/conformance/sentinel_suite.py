#!/usr/bin/env python3
"""Multi-node Valkey Sentinel HA conformance suite for bloodkey (v0.9.0).

Spins up a real 6-process HA deployment:
  - 1 Primary + 2 Replicas (different replica-priority: 10 vs 50)
  - 3 Valkey Sentinel instances (quorum = 2)

Verifies:
  1. Bootstrap, __sentinel__:hello Pub/Sub auto-discovery, ROLE, INFO # Sentinel,
     and all core SENTINEL subcommands (PRIMARY/MASTER, REPLICAS, SENTINELS,
     GET-PRIMARY-ADDR-BY-NAME, CKQUORUM, INFO-CACHE, CONFIG, DEBUG, HELP, MYID)
  2. Real valkey-py Sentinel client discovery & master_for / slave_for read/write
  3. Automatic crash failover: SIGKILL primary -> SDOWN -> ODOWN -> majority
     election -> priority-10 replica promoted -> +switch-master Pub/Sub event ->
     all 3 Sentinels converge -> remaining replica reconfigured & replicates writes
  4. Manual SENTINEL FAILOVER, runtime MONITOR/SET/RESET/REMOVE & FLUSHCONFIG
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time


def resp_cmd(*args: bytes) -> bytes:
    parts = [f"*{len(args)}\r\n".encode()]
    for a in args:
        parts.append(f"${len(a)}\r\n".encode() + a + b"\r\n")
    return b"".join(parts)


def read_resp(sock: socket.socket):
    buf = bytearray()

    def readline() -> bytes:
        while True:
            idx = buf.find(b"\r\n")
            if idx != -1:
                line = bytes(buf[:idx])
                del buf[: idx + 2]
                return line
            ch = sock.recv(4096)
            if not ch:
                raise EOFError("socket closed")
            buf.extend(ch)

    def readexact(n: int) -> bytes:
        while len(buf) < n:
            ch = sock.recv(4096)
            if not ch:
                raise EOFError("socket closed")
            buf.extend(ch)
        out = bytes(buf[:n])
        del buf[:n]
        return out

    def parse():
        line = readline()
        if not line:
            return None
        p = line[:1]
        body = line[1:]
        if p == b"+":
            return body.decode("utf-8", errors="replace")
        if p == b"-":
            return ("ERR", body.decode("utf-8", errors="replace"))
        if p == b":":
            return int(body)
        if p == b"$":
            n = int(body)
            if n < 0:
                return None
            data = readexact(n)
            readexact(2)
            return data.decode("utf-8", errors="replace")
        if p == b"*" or p == b">":
            n = int(body)
            if n < 0:
                return None
            return [parse() for _ in range(n)]
        return line.decode("utf-8", errors="replace")

    return parse()


def cmd(port: int, *args: str, timeout: float = 3.0):
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as s:
        s.settimeout(timeout)
        s.sendall(resp_cmd(*(a.encode() for a in args)))
        return read_resp(s)


def wait_port(port: int, timeout: float = 5.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"port {port} did not open")


def wait_until(pred, timeout: float = 12.0, interval: float = 0.15) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if pred():
                return True
        except Exception:
            pass
        time.sleep(interval)
    return False


def pairs_to_dict(arr) -> dict:
    return {arr[i]: arr[i + 1] for i in range(0, len(arr) - 1, 2)}


def run_suite(binary: str) -> int:
    passed = 0
    failed = 0

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal passed, failed
        if cond:
            passed += 1
            print(f"  PASS  {name}")
        else:
            failed += 1
            print(f"  FAIL  {name}: {detail}")

    tmp = tempfile.mkdtemp(prefix="bk_sentinel_")
    procs = []
    try:
        p_port = 16901
        r1_port = 16902
        r2_port = 16903
        s_ports = [26901, 26902, 26903]

        # Start 1 Primary + 2 Replicas (r1 has priority 10, r2 has priority 50)
        d_p = os.path.join(tmp, "p")
        d_r1 = os.path.join(tmp, "r1")
        d_r2 = os.path.join(tmp, "r2")
        for d in (d_p, d_r1, d_r2):
            os.makedirs(d, exist_ok=True)

        p_proc = subprocess.Popen(
            [binary, "--port", str(p_port), "--dir", d_p, "--replica-priority", "100"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        r1_proc = subprocess.Popen(
            [binary, "--port", str(r1_port), "--dir", d_r1, "--replicaof", "127.0.0.1", str(p_port), "--replica-priority", "10"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        r2_proc = subprocess.Popen(
            [binary, "--port", str(r2_port), "--dir", d_r2, "--replicaof", "127.0.0.1", str(p_port), "--replica-priority", "50"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        procs.extend([p_proc, r1_proc, r2_proc])
        for pt in (p_port, r1_port, r2_port):
            wait_port(pt)

        # Wait until both replicas are online on primary
        assert wait_until(lambda: "connected_slaves:2" in str(cmd(p_port, "INFO")), timeout=8.0), "replicas failed to sync"
        assert cmd(p_port, "SET", "seed", "before_failover") == "OK"
        assert wait_until(lambda: cmd(r1_port, "GET", "seed") == "before_failover" and cmd(r2_port, "GET", "seed") == "before_failover", timeout=5.0)

        # Start 3 Sentinel instances using sentinel.conf files
        s_confs = []
        for idx, sp in enumerate(s_ports):
            sc = os.path.join(tmp, f"sentinel_{idx}.conf")
            with open(sc, "w") as f:
                f.write(
                    f"port {sp}\n"
                    f"sentinel announce-ip 127.0.0.1\n"
                    f"sentinel announce-port {sp}\n"
                    f"sentinel monitor mymaster 127.0.0.1 {p_port} 2\n"
                    f"sentinel down-after-milliseconds mymaster 1200\n"
                    f"sentinel failover-timeout mymaster 8000\n"
                    f"sentinel parallel-syncs mymaster 2\n"
                )
            s_confs.append(sc)
            sproc = subprocess.Popen(
                [binary, "--sentinel", "--config", sc],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            procs.append(sproc)
        for sp in s_ports:
            wait_port(sp)

        # 1. Wait for __sentinel__:hello discovery of 2 peer Sentinels + 2 replicas across all 3 Sentinels
        def all_discovered() -> bool:
            for sp in s_ports:
                m = pairs_to_dict(cmd(sp, "SENTINEL", "PRIMARY", "mymaster"))
                if int(m.get("num-slaves", "0")) < 2 or int(m.get("num-other-sentinels", "0")) < 2:
                    return False
            return True

        ok_disc = wait_until(all_discovered, timeout=10.0)
        role_r = cmd(s_ports[0], "ROLE")
        info_r = cmd(s_ports[0], "INFO")
        myid_r = cmd(s_ports[0], "SENTINEL", "MYID")
        addr_r = cmd(s_ports[0], "SENTINEL", "GET-PRIMARY-ADDR-BY-NAME", "mymaster")
        ckq_r = cmd(s_ports[0], "SENTINEL", "CKQUORUM", "mymaster")
        reps_r = [pairs_to_dict(x) for x in cmd(s_ports[0], "SENTINEL", "REPLICAS", "mymaster")]
        peers_r = [pairs_to_dict(x) for x in cmd(s_ports[0], "SENTINEL", "SENTINELS", "mymaster")]
        ic_r = cmd(s_ports[0], "SENTINEL", "INFO-CACHE", "mymaster")
        cfg_r = cmd(s_ports[0], "SENTINEL", "CONFIG", "GET", "*")
        help_r = cmd(s_ports[0], "SENTINEL", "HELP")
        dbg_r = cmd(s_ports[0], "SENTINEL", "DEBUG")
        ps_r = cmd(s_ports[0], "SENTINEL", "PENDING-SCRIPTS")
        prios = sorted(int(r["slave-priority"]) for r in reps_r)

        check(
            "3-Sentinel bootstrap, __sentinel__:hello auto-discovery, ROLE/INFO & subcommands",
            ok_disc
            and role_r == ["sentinel", ["mymaster"]]
            and "# Sentinel" in str(info_r)
            and isinstance(myid_r, str) and len(myid_r) == 40
            and addr_r == ["127.0.0.1", str(p_port)]
            and isinstance(ckq_r, str) and ckq_r.startswith("OK 3 usable Sentinels")
            and len(reps_r) == 2 and prios == [10, 50]
            and len(peers_r) == 2
            and isinstance(ic_r, list) and len(ic_r) == 1
            and isinstance(cfg_r, list) and "announce-ip" in cfg_r
            and isinstance(help_r, list) and len(help_r) >= 10
            and isinstance(dbg_r, list) and "ping-period" in dbg_r
            and ps_r == [],
            repr((ok_disc, role_r, addr_r, ckq_r, prios, len(peers_r))),
        )

        # 2. Real valkey-py Sentinel client (if valkey package available)
        try:
            from valkey.sentinel import Sentinel as ValkeySentinel

            vs = ValkeySentinel([("127.0.0.1", sp) for sp in s_ports], socket_timeout=2.0)
            dm = vs.discover_master("mymaster")
            ds = vs.discover_slaves("mymaster")
            m_cli = vs.master_for("mymaster", socket_timeout=2.0, decode_responses=True)
            s_cli = vs.slave_for("mymaster", socket_timeout=2.0, decode_responses=True)
            m_cli.set("sentinel_py_k", "hello_sentinel")
            ok_rep = wait_until(lambda: s_cli.get("sentinel_py_k") == "hello_sentinel", timeout=4.0)
            check(
                "valkey-py Sentinel client discover_master/slaves & master_for/slave_for",
                dm == ("127.0.0.1", p_port) and len(ds) == 2 and ok_rep,
                repr((dm, ds, ok_rep)),
            )
        except ImportError:
            print("  SKIP  valkey-py not installed in this Python")

        # 3. Automatic crash failover (SIGKILL primary -> SDOWN -> ODOWN -> majority election -> priority-10 r1 promoted!)
        # Open a live PSUBSCRIBE * socket on S1 to capture +sdown / +odown / +switch-master events
        sub_sock = socket.create_connection(("127.0.0.1", s_ports[0]), timeout=2.0)
        sub_sock.sendall(resp_cmd(b"PSUBSCRIBE", b"*"))
        sub_sock.settimeout(0.5)
        _ = read_resp(sub_sock)  # psubscribe ack

        p_proc.kill()
        p_proc.wait(timeout=3.0)

        def all_switched_to_r1() -> bool:
            for sp in s_ports:
                a = cmd(sp, "SENTINEL", "GET-MASTER-ADDR-BY-NAME", "mymaster")
                if a != ["127.0.0.1", str(r1_port)]:
                    return False
            return True

        ok_failover = wait_until(all_switched_to_r1, timeout=14.0)
        # Drain Pub/Sub events from sub_sock (single buffered read so pipelined frames aren't dropped)
        raw_sub = bytearray()
        sub_sock.settimeout(0.4)
        try:
            while True:
                ch = sub_sock.recv(4096)
                if not ch:
                    break
                raw_sub.extend(ch)
        except (socket.timeout, OSError):
            pass
        sub_sock.close()

        class _MemSock:
            def __init__(self, data: bytes):
                self._mv = memoryview(data)
                self._off = 0
            def recv(self, n: int) -> bytes:
                if self._off >= len(self._mv):
                    return b""
                chunk = bytes(self._mv[self._off : self._off + n])
                self._off += len(chunk)
                return chunk

        # Parse all queued RESP frames from raw_sub
        events = []
        buf_sub = bytes(raw_sub)
        pos = 0
        def _parse_at(b: bytes, p: int):
            nl = b.find(b"\r\n", p)
            if nl == -1:
                return None, len(b)
            pfx = b[p:p + 1]
            body = b[p + 1:nl]
            p = nl + 2
            if pfx == b"+":
                return body.decode("utf-8", errors="replace"), p
            if pfx == b"-":
                return ("ERR", body.decode("utf-8", errors="replace")), p
            if pfx == b":":
                return int(body), p
            if pfx == b"$":
                ln = int(body)
                if ln < 0:
                    return None, p
                val = b[p:p + ln].decode("utf-8", errors="replace")
                return val, p + ln + 2
            if pfx in (b"*", b">"):
                ln = int(body)
                if ln < 0:
                    return None, p
                arr = []
                for _ in range(ln):
                    v, p = _parse_at(b, p)
                    arr.append(v)
                return arr, p
            return None, len(b)

        while pos < len(buf_sub):
            ev, pos = _parse_at(buf_sub, pos)
            if isinstance(ev, list) and len(ev) >= 4 and ev[0] == "pmessage":
                events.append((ev[2], ev[3]))

        ev_names = {e[0] for e in events}
        # Write to promoted primary (r1_port) and verify replication to r2_port!
        w_ok = cmd(r1_port, "SET", "after_crash", "promoted_r1") == "OK"
        r2_got = wait_until(lambda: cmd(r2_port, "GET", "after_crash") == "promoted_r1", timeout=6.0)
        seed_preserved = cmd(r1_port, "GET", "seed") == "before_failover"

        check(
            "Primary SIGKILL -> SDOWN -> ODOWN -> majority election -> priority-10 r1 promoted + r2 reconfigured + Pub/Sub",
            ok_failover
            and w_ok
            and r2_got
            and seed_preserved
            and "+switch-master" in ev_names
            and ("+sdown" in ev_names or "+odown" in ev_names),
            repr((ok_failover, w_ok, r2_got, seed_preserved, sorted(ev_names))),
        )

        # 4. Manual SENTINEL FAILOVER (r1 -> r2) + dynamic MONITOR/SET/RESET/REMOVE & FLUSHCONFIG
        # Wait until r2 is online on r1 before triggering manual failover
        assert wait_until(lambda: "connected_slaves:1" in str(cmd(r1_port, "INFO")), timeout=6.0)
        r_mf = cmd(s_ports[0], "SENTINEL", "FAILOVER", "mymaster")
        ok_mf = wait_until(
            lambda: all(cmd(sp, "SENTINEL", "GET-PRIMARY-ADDR-BY-NAME", "mymaster") == ["127.0.0.1", str(r2_port)] for sp in s_ports),
            timeout=10.0,
        )
        # Runtime MONITOR / SET / RESET / REMOVE / FLUSHCONFIG
        r_mon = cmd(s_ports[0], "SENTINEL", "MONITOR", "tempgrp", "127.0.0.1", str(r2_port), "1")
        r_set = cmd(s_ports[0], "SENTINEL", "SET", "tempgrp", "down-after-milliseconds", "2500", "quorum", "2")
        r_rst = cmd(s_ports[0], "SENTINEL", "RESET", "temp*")
        r_rem = cmd(s_ports[0], "SENTINEL", "REMOVE", "tempgrp")
        r_fl = cmd(s_ports[0], "SENTINEL", "FLUSHCONFIG")
        with open(s_confs[0]) as f:
            flushed_txt = f.read()
        check(
            "Manual SENTINEL FAILOVER (r1->r2), runtime MONITOR/SET/RESET/REMOVE & FLUSHCONFIG persistence",
            r_mf == "OK"
            and ok_mf
            and r_mon == "OK"
            and r_set == "OK"
            and r_rst == 1
            and r_rem == "OK"
            and r_fl == "OK"
            and f"sentinel monitor mymaster 127.0.0.1 {r2_port}" in flushed_txt,
            repr((r_mf, ok_mf, r_mon, r_set, r_rst, r_rem, r_fl)),
        )
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    p.kill()
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\nValkey Sentinel HA suite summary: {passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: sentinel_suite.py <path-to-bloodkey-binary>")
        sys.exit(2)
    sys.exit(run_suite(sys.argv[1]))
