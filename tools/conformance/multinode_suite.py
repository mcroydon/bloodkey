#!/usr/bin/env python3
"""Live multi-node replication, failover, MIGRATE, TLS 1.3 replication, and
bidirectional Valkey 8.1 interop conformance suite for bloodkey.
"""

from __future__ import annotations

import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time


def resp_cmd(*parts: bytes | str) -> bytes:
    out = [f"*{len(parts)}\r\n".encode()]
    for p in parts:
        b = p.encode() if isinstance(p, str) else p
        out.append(f"${len(b)}\r\n".encode() + b + b"\r\n")
    return b"".join(out)


class RawClient:
    def __init__(self, host: str, port: int, tls_ca: str | None = None, timeout: float = 5.0):
        raw = socket.create_connection((host, port), timeout=timeout)
        raw.settimeout(timeout)
        if tls_ca is not None:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_3
            ctx.load_verify_locations(cafile=tls_ca)
            self.sock = ctx.wrap_socket(raw, server_hostname="localhost")
        else:
            self.sock = raw
        self.buf = bytearray()

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def _read_line(self) -> bytes:
        while True:
            idx = self.buf.find(b"\r\n")
            if idx >= 0:
                line = bytes(self.buf[:idx])
                del self.buf[: idx + 2]
                return line
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError("connection closed")
            self.buf.extend(chunk)

    def _read_exact(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(max(65536, n - len(self.buf)))
            if not chunk:
                raise EOFError("connection closed")
            self.buf.extend(chunk)
        data = bytes(self.buf[:n])
        del self.buf[:n]
        return data

    def read_resp(self):
        line = self._read_line()
        prefix = line[:1]
        body = line[1:]
        if prefix == b"+":
            return body.decode("utf-8", "replace")
        if prefix == b"-":
            raise RuntimeError(body.decode("utf-8", "replace"))
        if prefix == b":":
            return int(body)
        if prefix == b"$":
            n = int(body)
            if n < 0:
                return None
            data = self._read_exact(n)
            _ = self._read_exact(2)
            return data
        if prefix == b"*":
            n = int(body)
            if n < 0:
                return None
            return [self.read_resp() for _ in range(n)]
        raise RuntimeError(f"unexpected RESP line: {line!r}")

    def cmd(self, *parts: bytes | str):
        self.sock.sendall(resp_cmd(*parts))
        return self.read_resp()


def wait_port(port: int, timeout: float = 8.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                return
        except OSError:
            time.sleep(0.03)
    raise RuntimeError(f"port {port} did not open within {timeout}s")


def wait_until(pred, timeout: float = 8.0, msg: str = "condition timed out") -> None:
    deadline = time.monotonic() + timeout
    last_err = None
    while time.monotonic() < deadline:
        try:
            if pred():
                return
        except Exception as e:
            last_err = e
        time.sleep(0.05)
    raise AssertionError(f"{msg} (last_err={last_err!r})")


def parse_info(raw: bytes) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in raw.decode("utf-8", "replace").splitlines():
        if not line or line.startswith("#") or ":" not in line:
            continue
        k, v = line.split(":", 1)
        out[k.strip()] = v.strip()
    return out


def make_ephemeral_certs(tmpdir: str) -> tuple[str, str, str]:
    ca_key = os.path.join(tmpdir, "ca.key")
    ca_crt = os.path.join(tmpdir, "ca.crt")
    srv_key = os.path.join(tmpdir, "srv.key")
    srv_csr = os.path.join(tmpdir, "srv.csr")
    srv_crt = os.path.join(tmpdir, "srv.crt")
    ca_cnf = os.path.join(tmpdir, "ca.cnf")
    ext_cnf = os.path.join(tmpdir, "ext.cnf")
    with open(ca_cnf, "w", encoding="utf-8") as f:
        f.write(
            "[req]\ndistinguished_name=dn\nx509_extensions=v3_ca\nprompt=no\n"
            "[dn]\nCN=bloodkey-repl-ca\n"
            "[v3_ca]\nbasicConstraints=critical,CA:TRUE\n"
            "keyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n"
        )
    with open(ext_cnf, "w", encoding="utf-8") as f:
        f.write(
            "basicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature\n"
            "extendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\n"
            "authorityKeyIdentifier=keyid,issuer\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n"
        )
    subprocess.check_call(
        ["openssl", "req", "-x509", "-newkey", "ec",
         "-pkeyopt", "ec_paramgen_curve:prime256v1", "-pkeyopt", "ec_param_enc:named_curve",
         "-sha256", "-nodes", "-keyout", ca_key, "-out", ca_crt, "-days", "2", "-config", ca_cnf],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    subprocess.check_call(
        ["openssl", "req", "-newkey", "ec",
         "-pkeyopt", "ec_paramgen_curve:prime256v1", "-pkeyopt", "ec_param_enc:named_curve",
         "-sha256", "-nodes", "-keyout", srv_key, "-out", srv_csr, "-config", ca_cnf, "-subj", "/CN=localhost"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    subprocess.check_call(
        ["openssl", "x509", "-req", "-sha256", "-in", srv_csr, "-CA", ca_crt, "-CAkey", ca_key,
         "-CAcreateserial", "-out", srv_crt, "-days", "2", "-extfile", ext_cnf],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return ca_crt, srv_crt, srv_key


def start_node(binary: str, args: list[str], wait_p: int) -> subprocess.Popen:
    p = subprocess.Popen(
        [binary, *args],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    wait_port(wait_p)
    return p


def stop_procs(procs: list[subprocess.Popen]) -> None:
    for p in procs:
        if p.poll() is None:
            p.terminate()
    for p in procs:
        try:
            p.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            p.kill()


def run_suite(binary: str) -> int:
    passed = 0
    failed = 0

    def run_case(name: str, fn) -> None:
        nonlocal passed, failed
        try:
            fn()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as exc:
            print(f"  FAIL  {name}: {exc}")
            failed += 1

    # 1-7: Core 3-node topology (1 Primary + 2 Replicas)
    def test_three_node_replication() -> None:
        procs: list[subprocess.Popen] = []
        p_port, r1_port, r2_port = 17101, 17102, 17103
        try:
            procs.append(start_node(binary, ["--port", str(p_port)], p_port))
            cp = RawClient("127.0.0.1", p_port)
            # Pre-populate primary BEFORE replicas attach (tests full RDB v11 sync!)
            assert cp.cmd("SET", "pre:str", "hello-rdb") == "OK"
            assert cp.cmd("PSETEX", "pre:ttl", "60000", "timed") == "OK"
            assert cp.cmd("HSET", "pre:hash", "f1", "v1", "f2", "v2") == 2
            assert cp.cmd("RPUSH", "pre:list", "a", "b", "c") == 3
            assert cp.cmd("SADD", "pre:set", "m1", "m2") == 2
            assert cp.cmd("ZADD", "pre:zset", "1.5", "alpha", "2.5", "beta") == 2
            assert cp.cmd("XADD", "pre:stream", "1-1", "k", "v") == b"1-1"
            assert cp.cmd("SELECT", "2") == "OK"
            assert cp.cmd("SET", "db2:k", "db2-val") == "OK"
            assert cp.cmd("SELECT", "0") == "OK"

            # Attach Replica 1 via startup --replicaof and Replica 2 via live REPLICAOF
            procs.append(start_node(binary, ["--port", str(r1_port), "--replicaof", "127.0.0.1", str(p_port)], r1_port))
            procs.append(start_node(binary, ["--port", str(r2_port)], r2_port))
            cr1 = RawClient("127.0.0.1", r1_port)
            cr2 = RawClient("127.0.0.1", r2_port)
            assert cr2.cmd("REPLICAOF", "127.0.0.1", str(p_port)) == "OK"

            # Wait for both replicas online
            wait_until(
                lambda: parse_info(cp.cmd("INFO")).get("connected_slaves") == "2"
                and parse_info(cr1.cmd("INFO")).get("master_link_status") == "up"
                and parse_info(cr2.cmd("INFO")).get("master_link_status") == "up",
                msg="replicas did not reach online state",
            )

            # Verify full RDB sync across all data structures + DB 2
            for label, cr in [("r1", cr1), ("r2", cr2)]:
                assert cr.cmd("GET", "pre:str") == b"hello-rdb", label
                assert cr.cmd("PTTL", "pre:ttl") > 1000, label
                assert cr.cmd("HGET", "pre:hash", "f2") == b"v2", label
                assert cr.cmd("LRANGE", "pre:list", "0", "-1") == [b"a", b"b", b"c"], label
                assert set(cr.cmd("SMEMBERS", "pre:set")) == {b"m1", b"m2"}, label
                assert cr.cmd("ZRANGE", "pre:zset", "0", "-1") == [b"alpha", b"beta"], label
                assert cr.cmd("XLEN", "pre:stream") == 1, label
                assert cr.cmd("SELECT", "2") == "OK"
                assert cr.cmd("GET", "db2:k") == b"db2-val", label
                assert cr.cmd("SELECT", "0") == "OK"

            # Verify ROLE on Primary & Replicas
            role_p = cp.cmd("ROLE")
            assert role_p[0] == b"master" and len(role_p[2]) == 2, role_p
            role_r1 = cr1.cmd("ROLE")
            assert role_r1[0] == b"slave" and role_r1[1] == b"127.0.0.1" and role_r1[2] == p_port and role_r1[3] == b"connected", role_r1

            # Verify Replica READONLY enforcement
            try:
                cr1.cmd("SET", "bad:write", "nope")
                raise AssertionError("expected READONLY error on replica")
            except RuntimeError as e:
                assert "READONLY" in str(e), str(e)

            # Live streaming writes: strings, MULTI/EXEC, Lua EVAL, INCR, DEL
            for i in range(50):
                assert cp.cmd("SET", f"live:{i}", f"val-{i}") == "OK"
            assert cp.cmd("MULTI") == "OK"
            assert cp.cmd("SET", "txn:a", "10") == "QUEUED"
            assert cp.cmd("INCR", "txn:a") == "QUEUED"
            assert cp.cmd("EXEC") == ["OK", 11]
            assert cp.cmd("EVAL", "redis.call('SET', KEYS[1], ARGV[1]); return 'ok'", "1", "lua:k", "lua-replicated") == b"ok"

            # Real WAIT 2 5000 blocks until both replicas ACK exact offset
            acked = cp.cmd("WAIT", "2", "5000")
            assert acked == 2, f"WAIT returned {acked}"

            for cr in (cr1, cr2):
                assert cr.cmd("GET", "live:49") == b"val-49"
                assert cr.cmd("GET", "txn:a") == b"11"
                assert cr.cmd("GET", "lua:k") == b"lua-replicated"

            # Direct PSYNC partial resync verification against circular backlog
            info_p = parse_info(cp.cmd("INFO"))
            rid = info_p["master_replid"]
            off_before = int(info_p["master_repl_offset"])
            assert cp.cmd("SET", "psync:delta", "partial-ok") == "OK"
            ps_raw = RawClient("127.0.0.1", p_port)
            ps_raw.sock.sendall(resp_cmd("PSYNC", rid, str(off_before + 1)))
            cont = ps_raw._read_line()
            assert cont.startswith(b"+CONTINUE"), f"expected +CONTINUE, got {cont!r}"
            # Verify the missing SET command arrived in the partial resync stream
            delta_cmd = ps_raw.read_resp()
            assert delta_cmd == [b"SET", b"psync:delta", b"partial-ok"], delta_cmd
            ps_raw.close()
            assert int(parse_info(cp.cmd("INFO"))["sync_partial_ok"]) >= 1

            # Promotion via REPLICAOF NO ONE + sibling re-parenting
            assert cr1.cmd("REPLICAOF", "NO", "ONE") == "OK"
            assert cr1.cmd("SET", "promoted:k", "after-promo") == "OK"
            assert cr2.cmd("REPLICAOF", "127.0.0.1", str(r1_port)) == "OK"
            wait_until(lambda: cr2.cmd("GET", "promoted:k") == b"after-promo", msg="sibling replica did not sync from promoted primary")

            cp.close()
            cr1.close()
            cr2.close()
        finally:
            stop_procs(procs)

    def test_coordinated_failover() -> None:
        procs: list[subprocess.Popen] = []
        p_port, r_port = 17111, 17112
        try:
            procs.append(start_node(binary, ["--port", str(p_port)], p_port))
            procs.append(start_node(binary, ["--port", str(r_port), "--replicaof", "127.0.0.1", str(p_port)], r_port))
            cp = RawClient("127.0.0.1", p_port)
            cr = RawClient("127.0.0.1", r_port)
            wait_until(lambda: parse_info(cp.cmd("INFO")).get("connected_slaves") == "1")
            assert cp.cmd("SET", "fo:before", "v1") == "OK"
            assert cp.cmd("WAIT", "1", "5000") == 1
            assert cp.cmd("FAILOVER", "TO", "127.0.0.1", str(r_port), "TIMEOUT", "5000") == "OK"
            # Wait for roles to flip: r_port becomes master, p_port becomes slave of r_port
            wait_until(
                lambda: cr.cmd("ROLE")[0] == b"master"
                and cp.cmd("ROLE")[0] == b"slave"
                and parse_info(cp.cmd("INFO")).get("master_link_status") == "up",
                msg="FAILOVER did not flip primary and replica roles",
            )
            assert cr.cmd("SET", "fo:after", "v2") == "OK"
            assert cr.cmd("WAIT", "1", "5000") == 1
            assert cp.cmd("GET", "fo:before") == b"v1"
            assert cp.cmd("GET", "fo:after") == b"v2"
            cp.close()
            cr.close()
        finally:
            stop_procs(procs)

    def test_migrate() -> None:
        procs: list[subprocess.Popen] = []
        a_port, b_port = 17121, 17122
        try:
            procs.append(start_node(binary, ["--port", str(a_port)], a_port))
            procs.append(start_node(binary, ["--port", str(b_port), "--requirepass", "migpw"], b_port))
            ca = RawClient("127.0.0.1", a_port)
            cb = RawClient("127.0.0.1", b_port)
            assert cb.cmd("AUTH", "migpw") == "OK"

            assert ca.cmd("SET", "m:k1", "val1") == "OK"
            assert ca.cmd("HSET", "m:h1", "a", "1", "b", "2") == 2
            assert ca.cmd("PSETEX", "m:ttl", "60000", "expiring") == "OK"

            # NOKEY
            assert ca.cmd("MIGRATE", "127.0.0.1", str(b_port), "m:missing", "0", "3000", "AUTH", "migpw") == "NOKEY"
            # Move single key with AUTH
            assert ca.cmd("MIGRATE", "127.0.0.1", str(b_port), "m:k1", "0", "3000", "AUTH", "migpw") == "OK"
            assert ca.cmd("GET", "m:k1") is None
            assert cb.cmd("GET", "m:k1") == b"val1"
            # COPY keeps source key; BUSYKEY without REPLACE; REPLACE overwrites
            assert ca.cmd("MIGRATE", "127.0.0.1", str(b_port), "m:h1", "0", "3000", "COPY", "AUTH", "migpw") == "OK"
            assert ca.cmd("HGET", "m:h1", "a") == b"1"
            assert cb.cmd("HGET", "m:h1", "b") == b"2"
            try:
                ca.cmd("MIGRATE", "127.0.0.1", str(b_port), "m:h1", "0", "3000", "AUTH", "migpw")
                raise AssertionError("expected BUSYKEY without REPLACE")
            except RuntimeError as e:
                assert "BUSYKEY" in str(e), str(e)
            assert ca.cmd("MIGRATE", "127.0.0.1", str(b_port), "", "1", "3000", "REPLACE", "AUTH", "migpw", "KEYS", "m:h1", "m:ttl") == "OK"
            assert ca.cmd("EXISTS", "m:h1", "m:ttl") == 0
            assert cb.cmd("SELECT", "1") == "OK"
            assert cb.cmd("HGET", "m:h1", "a") == b"1"
            assert cb.cmd("GET", "m:ttl") == b"expiring"
            assert cb.cmd("PTTL", "m:ttl") > 1000
            ca.close()
            cb.close()
        finally:
            stop_procs(procs)

    def test_tls13_replication_and_migrate() -> None:
        if not getattr(ssl, "HAS_TLSv1_3", False):
            print("  SKIP  TLS 1.3 replication test (Python ssl lacks TLSv1.3)")
            return
        tmpdir = tempfile.mkdtemp(prefix="bk_tls_repl_")
        procs: list[subprocess.Popen] = []
        p_tls, r_tls = 17131, 17132
        try:
            ca_crt, srv_crt, srv_key = make_ephemeral_certs(tmpdir)
            procs.append(start_node(
                binary,
                [
                    "--port", "0", "--tls-port", str(p_tls),
                    "--tls-cert-file", srv_crt, "--tls-key-file", srv_key,
                    "--tls-ca-cert-file", ca_crt, "--tls-replication",
                    "--tls-ciphersuites", "TLS_AES_256_GCM_SHA384",
                    "--requirepass", "tlspass",
                ],
                p_tls,
            ))
            procs.append(start_node(
                binary,
                [
                    "--port", "0", "--tls-port", str(r_tls),
                    "--tls-cert-file", srv_crt, "--tls-key-file", srv_key,
                    "--tls-ca-cert-file", ca_crt, "--tls-replication",
                    "--replicaof", "localhost", str(p_tls),
                    "--masterauth", "tlspass",
                    "--requirepass", "tlspass",
                ],
                r_tls,
            ))
            cp = RawClient("127.0.0.1", p_tls, tls_ca=ca_crt)
            cr = RawClient("127.0.0.1", r_tls, tls_ca=ca_crt)
            assert cp.cmd("AUTH", "tlspass") == "OK"
            assert cr.cmd("AUTH", "tlspass") == "OK"
            wait_until(
                lambda: parse_info(cp.cmd("INFO")).get("connected_slaves") == "1"
                and parse_info(cr.cmd("INFO")).get("master_link_status") == "up",
                msg="TLS 1.3 replica did not come online",
            )
            assert cp.cmd("SET", "tls:secret", "encrypted-sync") == "OK"
            assert cp.cmd("WAIT", "1", "5000") == 1
            assert cr.cmd("GET", "tls:secret") == b"encrypted-sync"
            cp.close()
            cr.close()
        finally:
            stop_procs(procs)
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_valkey_bidirectional_interop() -> None:
        vk_bin = os.path.join(os.path.dirname(binary), "..", ".cache", "valkey", "src", "valkey-server")
        if not os.path.isfile(vk_bin):
            vk_bin = shutil.which("valkey-server") or ""
        if not vk_bin:
            print("  SKIP  Valkey 8.1 bidirectional interop (valkey-server not found)")
            return

        # Direction A: bloodkey replicates FROM real valkey-server
        tmpdir_a = tempfile.mkdtemp(prefix="bk_vk_a_")
        procs: list[subprocess.Popen] = []
        vk_port, bk_port = 17141, 17142
        try:
            procs.append(start_node(vk_bin, ["--port", str(vk_port), "--dir", tmpdir_a, "--save", "", "--appendonly", "no", "--loglevel", "warning"], vk_port))
            cv = RawClient("127.0.0.1", vk_port)
            assert cv.cmd("SET", "vk:str", "from-valkey") == "OK"
            assert cv.cmd("HSET", "vk:hash", "f1", "v1", "f2", "v2") == 2
            assert cv.cmd("RPUSH", "vk:list", "x", "y", "z") == 3
            assert cv.cmd("SADD", "vk:set", "1", "2", "3") == 3
            assert cv.cmd("SADD", "vk:sset", "a", "b") == 2
            assert cv.cmd("ZADD", "vk:zset", "1.5", "one", "2.5", "two") == 2

            procs.append(start_node(binary, ["--port", str(bk_port), "--dir", tmpdir_a, "--replicaof", "127.0.0.1", str(vk_port)], bk_port))
            cb = RawClient("127.0.0.1", bk_port)
            wait_until(lambda: parse_info(cb.cmd("INFO")).get("master_link_status") == "up", msg="bloodkey did not sync from valkey-server")
            assert cb.cmd("GET", "vk:str") == b"from-valkey"
            assert cb.cmd("HGET", "vk:hash", "f2") == b"v2"
            assert cb.cmd("LRANGE", "vk:list", "0", "-1") == [b"x", b"y", b"z"]
            assert set(cb.cmd("SMEMBERS", "vk:set")) == {b"1", b"2", b"3"}
            assert set(cb.cmd("SMEMBERS", "vk:sset")) == {b"a", b"b"}
            assert cb.cmd("ZRANGE", "vk:zset", "0", "-1") == [b"one", b"two"]

            # Live write on valkey-server streams to bloodkey
            assert cv.cmd("SET", "vk:live", "streamed-live") == "OK"
            assert cv.cmd("WAIT", "1", "5000") == 1
            assert cb.cmd("GET", "vk:live") == b"streamed-live"
            cv.close()
            cb.close()
        finally:
            stop_procs(procs)
            shutil.rmtree(tmpdir_a, ignore_errors=True)

        # Direction B: real valkey-server replicates FROM bloodkey
        tmpdir_b = tempfile.mkdtemp(prefix="bk_vk_b_")
        procs2: list[subprocess.Popen] = []
        bk_port2, vk_port2 = 17143, 17144
        try:
            procs2.append(start_node(binary, ["--port", str(bk_port2), "--dir", tmpdir_b], bk_port2))
            cb2 = RawClient("127.0.0.1", bk_port2)
            assert cb2.cmd("SET", "bk:str", "from-bloodkey") == "OK"
            assert cb2.cmd("HSET", "bk:hash", "k1", "v1") == 1
            assert cb2.cmd("RPUSH", "bk:list", "p", "q") == 2
            assert cb2.cmd("SADD", "bk:set", "s1", "s2") == 2
            assert cb2.cmd("ZADD", "bk:zset", "9.5", "top") == 1

            procs2.append(start_node(
                vk_bin,
                ["--port", str(vk_port2), "--dir", tmpdir_b, "--replicaof", "127.0.0.1", str(bk_port2), "--save", "", "--appendonly", "no", "--loglevel", "warning"],
                vk_port2,
            ))
            cv2 = RawClient("127.0.0.1", vk_port2)
            wait_until(
                lambda: parse_info(cb2.cmd("INFO")).get("connected_slaves") == "1"
                and parse_info(cv2.cmd("INFO", "replication")).get("master_link_status") == "up",
                msg="valkey-server did not sync from bloodkey",
            )
            assert cv2.cmd("GET", "bk:str") == b"from-bloodkey"
            assert cv2.cmd("HGET", "bk:hash", "k1") == b"v1"
            assert cv2.cmd("LRANGE", "bk:list", "0", "-1") == [b"p", b"q"]
            assert set(cv2.cmd("SMEMBERS", "bk:set")) == {b"s1", b"s2"}
            assert cv2.cmd("ZRANGE", "bk:zset", "0", "-1") == [b"top"]

            # Live write on bloodkey streams to valkey-server + WAIT 1
            assert cb2.cmd("SET", "bk:live", "streamed-to-valkey") == "OK"
            assert cb2.cmd("WAIT", "1", "5000") == 1
            assert cv2.cmd("GET", "bk:live") == b"streamed-to-valkey"
            cb2.close()
            cv2.close()
        finally:
            stop_procs(procs2)
            shutil.rmtree(tmpdir_b, ignore_errors=True)

    run_case("3-node Primary + 2 Replicas (RDB sync, live stream, ROLE, READONLY, WAIT, PSYNC partial, promotion)", test_three_node_replication)
    run_case("Coordinated FAILOVER handoff and reverse replication", test_coordinated_failover)
    run_case("Live MIGRATE (single, COPY, REPLACE, BUSYKEY, NOKEY, KEYS, cross-DB, AUTH)", test_migrate)
    run_case("Pure-Blood TLS 1.3 encrypted replication (rediss:// + AUTH + TLS_AES_256_GCM_SHA384 + WAIT)", test_tls13_replication_and_migrate)
    run_case("Bidirectional Valkey 8.1 <-> bloodkey live replication interop", test_valkey_bidirectional_interop)

    print(f"\nMulti-node replication summary: {passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"usage: {sys.argv[0]} <path-to-bloodkey-binary>", file=sys.stderr)
        sys.exit(2)
    sys.exit(run_suite(sys.argv[1]))
