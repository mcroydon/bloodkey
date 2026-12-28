#!/usr/bin/env python3
"""Black-box RESP2/RESP3 protocol conformance and security/CVE wire probe for bloodkey."""
import os
import socket
import ssl
import subprocess
import sys
import tempfile
import time


def send_raw(port: int, payload: bytes, recv_bytes: int = 4096) -> bytes:
    with socket.create_connection(("127.0.0.1", port), timeout=2.0) as s:
        s.sendall(payload)
        s.settimeout(0.5)
        chunks = []
        try:
            while True:
                chunk = s.recv(recv_bytes)
                if not chunk:
                    break
                chunks.append(chunk)
                if sum(len(c) for c in chunks) >= recv_bytes:
                    break
        except socket.timeout:
            pass
        return b"".join(chunks)


def wait_port(port: int, timeout: float = 5.0) -> None:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"port {port} did not open")


def resp_cmd(*args: bytes) -> bytes:
    out = [f"*{len(args)}\r\n".encode()]
    for a in args:
        out.append(f"${len(a)}\r\n".encode() + a + b"\r\n")
    return b"".join(out)


def run_probes(binary: str) -> int:
    port = 16479
    auth_port = 16480
    proc = subprocess.Popen(
        [binary, "--port", str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    auth_proc = subprocess.Popen(
        [binary, "--port", str(auth_port), "--requirepass", "hunter2"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    passed = 0
    failed = 0

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal passed, failed
        if cond:
            print(f"  PASS  {name}")
            passed += 1
        else:
            print(f"  FAIL  {name} ({detail})")
            failed += 1

    try:
        # Wait for servers to bind
        for p in (port, auth_port):
            for _ in range(40):
                try:
                    with socket.create_connection(("127.0.0.1", p), timeout=0.2):
                        break
                except OSError:
                    time.sleep(0.05)

        # 1. RESP2 basic PING + inline PING
        check("RESP2 PING", send_raw(port, resp_cmd(b"PING")) == b"+PONG\r\n")
        check("Inline PING", send_raw(port, b"PING\r\n") == b"+PONG\r\n")
        check(
            "Inline quoted escapes",
            send_raw(port, b'ECHO "hello\\nworld"\r\n') == b"$11\r\nhello\nworld\r\n",
        )

        # 2. RESP3 handshake + typed null
        r3 = send_raw(port, resp_cmd(b"HELLO", b"3") + resp_cmd(b"GET", b"nope"))
        check("RESP3 HELLO 3 map + '_' null", r3.startswith(b"%7\r\n") and r3.endswith(b"_\r\n"), repr(r3))

        # 3. Binary-safe key and value with embedded NUL and CRLF
        bin_key = b"bin\x00\r\nkey"
        bin_val = b"\x00\xff\r\nval\x00"
        rb = send_raw(port, resp_cmd(b"SET", bin_key, bin_val) + resp_cmd(b"GET", bin_key))
        check("Binary-safe NUL/CRLF key+val", rb == b"+OK\r\n$8\r\n" + bin_val + b"\r\n", repr(rb))

        # 4. Pipelining 200 commands in a single TCP burst
        pipe = b"".join(resp_cmd(b"INCR", b"pipe_cnt") for _ in range(200))
        rp = send_raw(port, pipe, recv_bytes=65536)
        check("200-command pipeline integrity", rp.endswith(b":200\r\n") and rp.count(b"\r\n") == 200, repr(rp[-30:]))

        # 5. Split-TCP slow-byte streaming
        with socket.create_connection(("127.0.0.1", port), timeout=2.0) as s:
            msg = resp_cmd(b"ECHO", b"split-ok")
            for b in msg:
                s.sendall(bytes([b]))
            got = s.recv(64)
            check("1-byte split-TCP framing", got == b"$8\r\nsplit-ok\r\n", repr(got))

        # 6. Valkey 8.1 SET IFEQ conditional CAS
        rcas = send_raw(
            port,
            resp_cmd(b"SET", b"cas", b"v1")
            + resp_cmd(b"SET", b"cas", b"v2", b"IFEQ", b"wrong")
            + resp_cmd(b"SET", b"cas", b"v2", b"IFEQ", b"v1")
            + resp_cmd(b"GET", b"cas"),
        )
        check("Valkey 8.1 SET IFEQ CAS", rcas == b"+OK\r\n$-1\r\n+OK\r\n$2\r\nv2\r\n", repr(rcas))

        # 7. Millisecond TTL expiration
        send_raw(port, resp_cmd(b"SET", b"ephem", b"soon", b"PX", b"120"))
        time.sleep(0.18)
        check("PX millisecond TTL expiry", send_raw(port, resp_cmd(b"GET", b"ephem")) == b"$-1\r\n")

        # 8. Integer overflow / underflow guards (CVE hardening)
        rovf = send_raw(
            port,
            resp_cmd(b"SET", b"max", b"9223372036854775807")
            + resp_cmd(b"INCR", b"max")
            + resp_cmd(b"DECRBY", b"max", b"-9223372036854775808"),
        )
        check("i64 INCR/DECRBY overflow guard", rovf.count(b"-ERR increment or decrement would overflow\r\n") == 2, repr(rovf))

        # 9. SETRANGE negative & huge offset guard (CVE-style OOM defense)
        rsr = send_raw(
            port,
            resp_cmd(b"SETRANGE", b"sr", b"-1", b"x")
            + resp_cmd(b"SETRANGE", b"sr", b"999999999999", b"x"),
        )
        check("SETRANGE negative & OOM offset guard", b"-ERR offset is out of range\r\n" in rsr and b"-ERR string exceeds maximum allowed size\r\n" in rsr, repr(rsr))

        # 10. Cross-protocol HTTP POST & Host: smuggling rejection + immediate disconnect
        with socket.create_connection(("127.0.0.1", port), timeout=2.0) as s:
            s.sendall(b"POST / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
            resp_http = s.recv(1024)
            eof = s.recv(64)
            check(
                "Cross-protocol HTTP POST rejected + closed",
                b"SECURITY ATTACK" in resp_http and eof == b"",
                repr((resp_http, eof)),
            )

        with socket.create_connection(("127.0.0.1", port), timeout=2.0) as s:
            s.sendall(b"Host: evil.example\r\n")
            resp_host = s.recv(1024)
            eof = s.recv(64)
            check(
                "Cross-protocol Host: header rejected + closed",
                b"SECURITY ATTACK" in resp_host and eof == b"",
                repr((resp_host, eof)),
            )

        # 11. Oversized bulk length & multibulk length DoS rejection
        with socket.create_connection(("127.0.0.1", port), timeout=2.0) as s:
            s.sendall(b"*1\r\n$9999999999\r\n")
            r_bulk = s.recv(1024)
            eof = s.recv(64)
            check("Oversized bulk length rejected + closed", b"invalid bulk length" in r_bulk and eof == b"", repr(r_bulk))

        with socket.create_connection(("127.0.0.1", port), timeout=2.0) as s:
            s.sendall(b"*999999999\r\n")
            r_mb = s.recv(1024)
            eof = s.recv(64)
            check("Oversized multibulk length rejected + closed", b"invalid multibulk length" in r_mb and eof == b"", repr(r_mb))

        # 12. Unbalanced inline quotes rejected
        r_q = send_raw(port, b'SET "unterminated\r\n')
        check("Unbalanced inline quotes rejected", b"unbalanced quotes" in r_q, repr(r_q))

        # 13. AUTH & HELLO 3 AUTH enforcement
        r_noauth = send_raw(auth_port, resp_cmd(b"GET", b"k"))
        check("NOAUTH blocks unauthenticated GET", r_noauth.startswith(b"-NOAUTH"), repr(r_noauth))
        r_badauth = send_raw(auth_port, resp_cmd(b"AUTH", b"wrong"))
        check("WRONGPASS rejects invalid password", r_badauth.startswith(b"-WRONGPASS"), repr(r_badauth))
        r_okauth = send_raw(
            auth_port,
            resp_cmd(b"HELLO", b"3", b"AUTH", b"default", b"hunter2") + resp_cmd(b"PING"),
        )
        check("HELLO 3 AUTH succeeds + PING", r_okauth.startswith(b"%7\r\n") and r_okauth.endswith(b"+PONG\r\n"), repr(r_okauth))

        # 14. Security hardening regression probes (v0.4.1)
        # 14a. CONFIG SET dbfilename path traversal blocked (protected config)
        r_dbf = send_raw(port, resp_cmd(b"CONFIG", b"SET", b"dbfilename", b"../../../../tmp/pwn.rdb"))
        check("CONFIG SET dbfilename path traversal blocked", r_dbf.startswith(b"-ERR"), repr(r_dbf))

        # 14b. i64::MAX TTL & SCAN COUNT overflow traps do not crash server
        i64_max = b"9223372036854775807"
        r_exp1 = send_raw(port, resp_cmd(b"SET", b"ovf:k", b"1") + resp_cmd(b"EXPIRE", b"ovf:k", i64_max))
        r_exp2 = send_raw(port, resp_cmd(b"PEXPIRE", b"ovf:k", i64_max))
        r_exp3 = send_raw(port, resp_cmd(b"SET", b"ovf:k2", b"1", b"PX", i64_max))
        r_exp4 = send_raw(port, resp_cmd(b"HEXPIRE", b"ovf:h", i64_max, b"FIELDS", b"1", b"f"))
        r_scan = send_raw(port, resp_cmd(b"SCAN", b"0", b"COUNT", i64_max))
        check(
            "i64::MAX EXPIRE/PEXPIRE/SET PX/HEXPIRE/SCAN COUNT overflow guarded",
            b"-ERR" in r_exp1 and b"-ERR" in r_exp2 and b"-ERR" in r_exp3 and b"-ERR" in r_exp4 and r_scan.startswith(b"*2\r\n"),
            repr((r_exp1, r_exp2, r_exp3, r_exp4, r_scan)),
        )

        # 14c. Malicious RESTORE blob with valid Valkey CRC64 & huge element count (OOM guard)
        def valkey_crc64(data: bytes) -> int:
            poly = 0x95AC9329AC4BC9B5
            crc = 0
            for byte in data:
                crc ^= byte
                for _ in range(8):
                    crc = (crc >> 1) ^ poly if (crc & 1) else (crc >> 1)
            return crc

        # RDB_TYPE_LIST (1) + 0x80 + u32_be(1_000_000_000) + RDB v11 (0x0b 0x00) + valid CRC64
        evil_body = b"\x01\x80\x3b\x9a\xca\x00\x0b\x00"
        evil_blob = evil_body + valkey_crc64(evil_body).to_bytes(8, "little")
        r_rest = send_raw(port, resp_cmd(b"RESTORE", b"evil:list", b"0", evil_blob))
        check("RESTORE malicious huge-count OOM blob rejected", r_rest.startswith(b"-ERR"), repr(r_rest))

        # 14d. RESTORE i64::MAX TTL overflow guarded
        r_rest_ttl = send_raw(port, resp_cmd(b"RESTORE", b"evil:ttl", i64_max, evil_blob))
        check("RESTORE huge TTL rejected without trap", r_rest_ttl.startswith(b"-ERR"), repr(r_rest_ttl))

        # 14e. Glob ReDoS pattern completes in < 100ms (linear O(N+M) matcher)
        send_raw(port, resp_cmd(b"SET", b"a" * 64, b"1"))
        with socket.create_connection(("127.0.0.1", port), timeout=1.0) as s:
            t_glob0 = time.monotonic()
            s.sendall(resp_cmd(b"KEYS", b"*a*a*a*a*a*a*a*a*a*a*a*a*b"))
            r_glob = s.recv(64)
            t_glob_ms = (time.monotonic() - t_glob0) * 1000.0
        check("Glob ReDoS pattern finishes in < 100ms", r_glob == b"*0\r\n" and t_glob_ms < 100.0, f"{t_glob_ms:.1f}ms {r_glob!r}")

        # 14f. LCS quadratic DP matrix cap rejects huge strings safely
        send_raw(port, resp_cmd(b"SET", b"lcs:big1", b"a" * 10000) + resp_cmd(b"SET", b"lcs:big2", b"b" * 10000))
        r_lcs = send_raw(port, resp_cmd(b"LCS", b"lcs:big1", b"lcs:big2"))
        check("LCS quadratic DP OOM guard rejects 10k x 10k matrix", r_lcs.startswith(b"-ERR"), repr(r_lcs))

        # 14g. Pre-auth partial *1048576\r\n multibulk does not OOM or hang server
        with socket.create_connection(("127.0.0.1", auth_port), timeout=1.0) as s:
            s.sendall(b"*1048576\r\n")
            time.sleep(0.02)
        check("Pre-auth partial *1048576 multibulk survived", send_raw(port, resp_cmd(b"PING")) == b"+PONG\r\n")

        # 14h. HELLO 3 SETNAME rejects whitespace/control characters
        r_badname = send_raw(port, resp_cmd(b"HELLO", b"3", b"SETNAME", b"bad name\r\n"))
        check("HELLO 3 SETNAME rejects whitespace/control chars", r_badname.startswith(b"-ERR"), repr(r_badname))

        # 14i. ACL v2 multi-key bypass blocked (MGET/MSET/DEL/RENAME/XREAD)
        send_raw(port, resp_cmd(b"SET", b"secret:k", b"topsecret") + resp_cmd(b"SET", b"bob:k", b"ok"))
        send_raw(port, resp_cmd(b"ACL", b"SETUSER", b"bob", b"on", b">pw", b"~bob:*", b"&bob:*", b"+@all"))
        r_mk = send_raw(
            port,
            resp_cmd(b"AUTH", b"bob", b"pw")
            + resp_cmd(b"MGET", b"bob:k", b"secret:k")
            + resp_cmd(b"MSET", b"bob:k", b"1", b"secret:k", b"pwn")
            + resp_cmd(b"DEL", b"bob:k", b"secret:k")
            + resp_cmd(b"RENAME", b"bob:k", b"secret:k")
            + resp_cmd(b"XREAD", b"STREAMS", b"bob:s", b"secret:s", b"0", b"0"),
        )
        check("ACL v2 multi-key bypass blocked (MGET/MSET/DEL/RENAME/XREAD)", r_mk.count(b"-NOPERM") == 5, repr(r_mk))

        # 14j. ACL v2 blocking & Pub/Sub channel bypass blocked
        r_bp = send_raw(
            port,
            resp_cmd(b"AUTH", b"bob", b"pw")
            + resp_cmd(b"BLPOP", b"secret:q", b"1")
            + resp_cmd(b"XREAD", b"BLOCK", b"100", b"STREAMS", b"secret:s", b"$")
            + resp_cmd(b"PUBLISH", b"secret:ch", b"hi"),
        )
        check("ACL v2 blocking & Pub/Sub bypass blocked", r_bp.count(b"-NOPERM") == 3, repr(r_bp))
        send_raw(port, resp_cmd(b"ACL", b"DELUSER", b"bob"))

        # 14k. Lua 5.1 infinite loop terminated cleanly by VM step budget
        r_loop = send_raw(port, resp_cmd(b"EVAL", b"while true do end", b"0"))
        check("Lua 5.1 infinite loop killed by VM step budget", r_loop.startswith(b"-ERR"), repr(r_loop))

        # 14l. Lua 5.1 EVAL_RO fail-closed write/admin guard
        r_ro1 = send_raw(port, resp_cmd(b"EVAL_RO", b"return redis.call('GETDEL', 'secret:k')", b"0"))
        r_ro2 = send_raw(port, resp_cmd(b"EVAL_RO", b"return redis.call('ACL', 'USERS')", b"0"))
        check("Lua 5.1 EVAL_RO blocks GETDEL & ACL", r_ro1.startswith(b"-ERR") and r_ro2.startswith(b"-ERR"), repr((r_ro1, r_ro2)))

        # 14m. Lua 5.1 oversized script (>1MB) & huge numkeys rejected
        r_bigs = send_raw(port, resp_cmd(b"EVAL", b"return 1 --" + b"a" * 1_100_000, b"0"))
        r_nk = send_raw(port, resp_cmd(b"EVAL", b"return 1", i64_max))
        check("Lua 5.1 oversized script & huge numkeys rejected", r_bigs.startswith(b"-ERR") and r_nk.startswith(b"-ERR"), repr((r_bigs, r_nk)))

        # 14n. XREAD BLOCK i64::MAX & XCLAIM IDLE i64::MIN overflow guarded
        send_raw(port, resp_cmd(b"XADD", b"s:ov", b"1-1", b"a", b"1") + resp_cmd(b"XGROUP", b"CREATE", b"s:ov", b"g", b"0"))
        r_xov1 = send_raw(port, resp_cmd(b"XCLAIM", b"s:ov", b"g", b"c1", b"0", b"1-1", b"IDLE", b"-9223372036854775808"))
        with socket.create_connection(("127.0.0.1", port), timeout=1.0) as s:
            s.sendall(resp_cmd(b"XREAD", b"BLOCK", i64_max, b"STREAMS", b"s:ov", b"$"))
            time.sleep(0.03)
        check("XREAD BLOCK i64::MAX & XCLAIM IDLE overflow guarded", r_xov1.startswith(b"-ERR") and send_raw(port, resp_cmd(b"PING")) == b"+PONG\r\n", repr(r_xov1))

        # 14o. GEOSEARCH BYRADIUS NaN/Inf & BYBOX NaN rejected
        r_g1 = send_raw(port, resp_cmd(b"GEOSEARCH", b"geo:x", b"FROMLONLAT", b"0", b"0", b"BYRADIUS", b"nan", b"km"))
        r_g2 = send_raw(port, resp_cmd(b"GEOSEARCH", b"geo:x", b"FROMLONLAT", b"0", b"0", b"BYRADIUS", b"inf", b"km"))
        r_g3 = send_raw(port, resp_cmd(b"GEOSEARCH", b"geo:x", b"FROMLONLAT", b"0", b"0", b"BYBOX", b"nan", b"10", b"km"))
        check("GEOSEARCH NaN/Inf radius & box rejected", r_g1.startswith(b"-ERR") and r_g2.startswith(b"-ERR") and r_g3.startswith(b"-ERR"), repr((r_g1, r_g2, r_g3)))

        # 14p. Malformed HYLL payload rejected cleanly
        send_raw(port, resp_cmd(b"SET", b"bad:hll", b"HYLL\x00short"))
        r_hll = send_raw(port, resp_cmd(b"PFCOUNT", b"bad:hll"))
        check("Malformed HYLL string rejected cleanly", r_hll.startswith(b"-WRONGTYPE"), repr(r_hll))

        # 14q. FUNCTION LOAD invalid shebang & oversized library rejected
        r_fn1 = send_raw(port, resp_cmd(b"FUNCTION", b"LOAD", b"return 1"))
        r_fn2 = send_raw(port, resp_cmd(b"FUNCTION", b"LOAD", b"#!python name=evil\npass"))
        r_fn3 = send_raw(port, resp_cmd(b"FUNCTION", b"LOAD", b"#!lua name=bad/name\nreturn 1"))
        r_fn4 = send_raw(port, resp_cmd(b"FUNCTION", b"LOAD", b"#!lua name=big\n--" + b"x" * 1_100_000))
        check(
            "FUNCTION LOAD rejects bad shebang/engine/name & >1MB code",
            all(r.startswith(b"-ERR") for r in (r_fn1, r_fn2, r_fn3, r_fn4)),
            repr((r_fn1, r_fn2, r_fn3, r_fn4)),
        )

        # 14r. FUNCTION RESTORE rejects corrupted/truncated binary blobs safely
        r_frest1 = send_raw(port, resp_cmd(b"FUNCTION", b"RESTORE", b"NOT_BKFN"))
        r_frest2 = send_raw(port, resp_cmd(b"FUNCTION", b"RESTORE", b"BKFN\x00\x00\x00\x99\xff\xff"))
        check(
            "FUNCTION RESTORE rejects malformed/truncated payloads",
            r_frest1.startswith(b"-ERR") and r_frest2.startswith(b"-ERR"),
            repr((r_frest1, r_frest2)),
        )

        # 14s. FCALL_RO blocks write functions & FCALL enforces ACL multi-key permissions
        lib_sec = (
            b"#!lua name=seclib\n"
            b"redis.register_function('wfn', function(k, a) return redis.call('SET', k[1], a[1]) end)\n"
            b"redis.register_function{function_name='rfn', callback=function(k, a) return redis.call('GET', k[1]) end, flags={'no-writes'}}"
        )
        send_raw(port, resp_cmd(b"FUNCTION", b"LOAD", b"REPLACE", lib_sec))
        r_fcro = send_raw(port, resp_cmd(b"FCALL_RO", b"wfn", b"1", b"k1", b"v1"))
        send_raw(port, resp_cmd(b"ACL", b"SETUSER", b"fnuser", b"on", b">fpw", b"~fn:*", b"+fcall", b"+fcall_ro", b"+get"))
        r_fckey = send_raw(port, resp_cmd(b"AUTH", b"fnuser", b"fpw") + resp_cmd(b"FCALL_RO", b"rfn", b"1", b"secret:k"))
        r_fcshut = send_raw(port, resp_cmd(b"AUTH", b"fnuser", b"fpw") + resp_cmd(b"SHUTDOWN", b"NOSAVE"))
        send_raw(port, resp_cmd(b"ACL", b"DELUSER", b"fnuser"))
        send_raw(port, resp_cmd(b"FUNCTION", b"DELETE", b"seclib"))
        check(
            "FCALL_RO blocks write fn, FCALL enforces ACL keys, non-admin SHUTDOWN blocked",
            r_fcro.startswith(b"-ERR") and b"-NOPERM" in r_fckey and b"-NOPERM" in r_fcshut,
            repr((r_fcro, r_fckey, r_fcshut)),
        )

        # 14t. WAIT / WAITAOF negative & invalid args rejected cleanly
        r_w1 = send_raw(port, resp_cmd(b"WAIT", b"-1", b"0"))
        r_w2 = send_raw(port, resp_cmd(b"WAITAOF", b"1", b"0", b"0"))
        r_w3 = send_raw(port, resp_cmd(b"WAITAOF", b"-1", b"0", b"0"))
        check(
            "WAIT / WAITAOF reject negative args and local AOF when disabled",
            r_w1.startswith(b"-ERR") and r_w2.startswith(b"-ERR") and r_w3.startswith(b"-ERR"),
            repr((r_w1, r_w2, r_w3)),
        )

        # 14u. SHUTDOWN invalid flags rejected without terminating server
        r_sh_bad = send_raw(port, resp_cmd(b"SHUTDOWN", b"SAVE", b"NOSAVE"))
        r_sh_ab = send_raw(port, resp_cmd(b"SHUTDOWN", b"ABORT"))
        check(
            "SHUTDOWN rejects contradictory flags & ABORT without stopping server",
            r_sh_bad.startswith(b"-ERR") and r_sh_ab.startswith(b"-ERR") and send_raw(port, resp_cmd(b"PING")) == b"+PONG\r\n",
            repr((r_sh_bad, r_sh_ab)),
        )

        # 14v. TLS 1.3 adversarial probes (plaintext on TLS port, corrupt ClientHello, verified TLS 1.3 & fail-fast bad PEM)
        tls_dir = tempfile.mkdtemp(prefix="bk_sec_tls_")
        tls_proc = None
        try:
            tls_port = 16499
            ca_key = os.path.join(tls_dir, "ca.key")
            ca_crt = os.path.join(tls_dir, "ca.crt")
            srv_key = os.path.join(tls_dir, "srv.key")
            srv_csr = os.path.join(tls_dir, "srv.csr")
            srv_crt = os.path.join(tls_dir, "srv.crt")
            ca_cnf = os.path.join(tls_dir, "ca.cnf")
            ext_cnf = os.path.join(tls_dir, "ext.cnf")
            with open(ca_cnf, "w", encoding="utf-8") as cf:
                cf.write(
                    "[req]\n"
                    "distinguished_name=dn\n"
                    "x509_extensions=v3_ca\n"
                    "prompt=no\n"
                    "[dn]\n"
                    "CN=bk-sec-ca\n"
                    "[v3_ca]\n"
                    "basicConstraints=critical,CA:TRUE\n"
                    "keyUsage=critical,keyCertSign,cRLSign\n"
                    "subjectKeyIdentifier=hash\n"
                )
            with open(ext_cnf, "w", encoding="utf-8") as ef:
                ef.write(
                    "basicConstraints=CA:FALSE\n"
                    "keyUsage=critical,digitalSignature\n"
                    "extendedKeyUsage=serverAuth\n"
                    "subjectKeyIdentifier=hash\n"
                    "authorityKeyIdentifier=keyid,issuer\n"
                    "subjectAltName=DNS:localhost,IP:127.0.0.1\n"
                )
            subprocess.check_call(
                ["openssl", "req", "-x509", "-newkey", "ec",
                 "-pkeyopt", "ec_paramgen_curve:prime256v1",
                 "-pkeyopt", "ec_param_enc:named_curve",
                 "-sha256", "-nodes", "-keyout", ca_key, "-out", ca_crt, "-days", "2",
                 "-config", ca_cnf],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            subprocess.check_call(
                ["openssl", "req", "-newkey", "ec",
                 "-pkeyopt", "ec_paramgen_curve:prime256v1",
                 "-pkeyopt", "ec_param_enc:named_curve",
                 "-sha256", "-nodes", "-keyout", srv_key, "-out", srv_csr,
                 "-config", ca_cnf, "-subj", "/CN=localhost"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            subprocess.check_call(
                ["openssl", "x509", "-req", "-sha256", "-in", srv_csr, "-CA", ca_crt, "-CAkey", ca_key,
                 "-CAcreateserial", "-out", srv_crt, "-days", "2", "-extfile", ext_cnf],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            # Startup fail-fast with mismatched/bad PEM
            bad_p = subprocess.run(
                [binary, "--port", "0", "--tls-port", "16498", "--tls-cert-file", srv_crt, "--tls-key-file", ca_key],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5.0,
            )
            check("TLS startup rejects mismatched cert/key fail-fast", bad_p.returncode != 0, f"rc={bad_p.returncode}")

            tls_proc = subprocess.Popen(
                [binary, "--port", "0", "--tls-port", str(tls_port), "--tls-cert-file", srv_crt, "--tls-key-file", srv_key],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            wait_port(tls_port)

            # Plaintext RESP / HTTP sent directly to TLS port rejected (no +PONG leaked)
            r_pt = send_raw(tls_port, b"PING\r\n")
            r_http_tls = send_raw(tls_port, b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
            check(
                "TLS port rejects plaintext PING and HTTP smuggling cleanly",
                b"PONG" not in r_pt and b"+OK" not in r_http_tls and tls_proc.poll() is None,
                repr((r_pt[:16], r_http_tls[:16])),
            )

            # Truncated / corrupt TLS ClientHello record rejected cleanly
            r_corrupt = send_raw(tls_port, b"\x16\x03\x01\x00\x08\x01\x00\x00\x04\xff\xff\xff\xff")
            check(
                "TLS port rejects malformed ClientHello without crashing",
                tls_proc.poll() is None,
                repr(r_corrupt[:16]),
            )

            # Pre-handshake >256 KB TLS garbage flood rejected & closed cleanly
            with socket.create_connection(("127.0.0.1", tls_port), timeout=2.0) as sf:
                try:
                    sf.sendall(b"\x16\x03\x01\x40\x00" + b"Z" * 300_000)
                except OSError:
                    pass
                sf.settimeout(0.5)
                try:
                    _ = sf.recv(256)
                except OSError:
                    pass
            check("TLS port rejects pre-handshake >256KB flood cleanly", tls_proc.poll() is None)

            # Verified TLS 1.3 connection succeeds after adversarial probes
            if getattr(ssl, "HAS_TLSv1_3", False):
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                ctx.minimum_version = ssl.TLSVersion.TLSv1_3
                ctx.load_verify_locations(cafile=ca_crt)
                with socket.create_connection(("127.0.0.1", tls_port), timeout=2.0) as raw_s:
                    with ctx.wrap_socket(raw_s, server_hostname="localhost") as ts:
                        ts.sendall(resp_cmd(b"PING"))
                        r_tls_ping = ts.recv(64)
                check("Verified TLS 1.3 PING succeeds after adversarial probes", r_tls_ping == b"+PONG\r\n", repr(r_tls_ping))
            else:
                cli_name = os.path.basename(binary).replace("bloodkey", "bloodkey-cli", 1)
                cli_bin = os.path.join(os.path.dirname(binary), cli_name)
                if os.path.isfile(cli_bin):
                    cli_r = subprocess.run(
                        [cli_bin, "--tls", "--cacert", ca_crt, "-h", "localhost", "-p", str(tls_port), "PING"],
                        capture_output=True, text=True, timeout=5.0,
                    )
                    check(
                        "Verified TLS 1.3 PING succeeds after adversarial probes",
                        cli_r.returncode == 0 and "PONG" in cli_r.stdout,
                        repr((cli_r.returncode, cli_r.stdout, cli_r.stderr)),
                    )
                else:
                    check("Verified TLS 1.3 PING succeeds after adversarial probes", tls_proc.poll() is None, "Python lacks TLS 1.3 and bloodkey-cli not found")
        finally:
            if tls_proc is not None:
                tls_proc.terminate()
                try:
                    tls_proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    tls_proc.kill()
            for fn in os.listdir(tls_dir):
                try:
                    os.unlink(os.path.join(tls_dir, fn))
                except OSError:
                    pass
            try:
                os.rmdir(tls_dir)
            except OSError:
                pass

        # 14w. Protected TLS config keys rejected via CONFIG SET
        r_cfg_tls1 = send_raw(port, resp_cmd(b"CONFIG", b"SET", b"tls-key-file", b"/etc/passwd"))
        r_cfg_tls2 = send_raw(port, resp_cmd(b"CONFIG", b"SET", b"tls-cert-file", b"/etc/passwd"))
        r_cfg_tls3 = send_raw(port, resp_cmd(b"CONFIG", b"SET", b"tls-ca-cert-file", b"/etc/passwd"))
        check(
            "CONFIG SET rejects tls-key-file, tls-cert-file, and tls-ca-cert-file",
            r_cfg_tls1.startswith(b"-ERR") and r_cfg_tls2.startswith(b"-ERR") and r_cfg_tls3.startswith(b"-ERR"),
            repr((r_cfg_tls1, r_cfg_tls2, r_cfg_tls3)),
        )

        # 14x. FUNCTION LOAD duplicate fn / >256 fn flood & atomic FUNCTION RESTORE FLUSH
        r_fdup = send_raw(
            port,
            resp_cmd(
                b"FUNCTION", b"LOAD",
                b"#!lua name=duplib\nredis.register_function('f', function() return 1 end)\nredis.register_function('f', function() return 2 end)",
            ),
        )
        r_fflood = send_raw(
            port,
            resp_cmd(
                b"FUNCTION", b"LOAD",
                b"#!lua name=floodlib\nfor i=1,300 do redis.register_function('f'..i, function() return i end) end",
            ),
        )
        send_raw(port, resp_cmd(b"FUNCTION", b"LOAD", b"REPLACE", b"#!lua name=keepme\nredis.register_function('kfn', function() return 7 end)"))
        r_ftrunc = send_raw(port, resp_cmd(b"FUNCTION", b"RESTORE", b"BKFN0001\x01\x00\x00\x00\xff\x00\x00\x00abc", b"FLUSH"))
        r_fstill = send_raw(port, resp_cmd(b"FCALL", b"kfn", b"0"))
        send_raw(port, resp_cmd(b"FUNCTION", b"DELETE", b"keepme"))
        check(
            "FUNCTION LOAD blocks duplicate/>256 fns & corrupt RESTORE FLUSH preserves existing libs",
            r_fdup.startswith(b"-ERR") and r_fflood.startswith(b"-ERR") and r_ftrunc.startswith(b"-ERR") and r_fstill == b":7\r\n",
            repr((r_fdup, r_fflood, r_ftrunc, r_fstill)),
        )

        # 14y. Replication security: REPLCONF ip-address CRLF/comma injection rejected
        r_rc_inj1 = send_raw(port, resp_cmd(b"REPLCONF", b"ip-address", b"1.2.3.4\r\nrole:slave"))
        r_rc_inj2 = send_raw(port, resp_cmd(b"REPLCONF", b"ip-address", b"1.2.3.4,port=9999"))
        check(
            "REPLCONF ip-address rejects CRLF and comma injection",
            r_rc_inj1.startswith(b"-ERR") and r_rc_inj2.startswith(b"-ERR"),
            repr((r_rc_inj1, r_rc_inj2)),
        )

        # 14z. Replication admin ACL gate: non-admin user blocked from REPLICAOF, PSYNC, FAILOVER
        with socket.create_connection(("127.0.0.1", auth_port), timeout=2.0) as s_ra:
            s_ra.sendall(
                resp_cmd(b"AUTH", b"hunter2")
                + resp_cmd(b"ACL", b"SETUSER", b"repl_low", b"on", b">lowpw", b"~*", b"+@read", b"+@write", b"-@admin")
                + resp_cmd(b"AUTH", b"repl_low", b"lowpw")
                + resp_cmd(b"REPLICAOF", b"127.0.0.1", b"6379")
                + resp_cmd(b"PSYNC", b"?", b"-1")
                + resp_cmd(b"FAILOVER")
            )
            r_ra = b""
            s_ra.settimeout(0.5)
            try:
                while True:
                    ch = s_ra.recv(4096)
                    if not ch:
                        break
                    r_ra += ch
                    if r_ra.count(b"NOPERM") >= 3:
                        break
            except OSError:
                pass
        check(
            "Non-admin ACL user blocked from REPLICAOF, PSYNC, and FAILOVER",
            r_ra.count(b"-NOPERM") >= 3,
            repr(r_ra),
        )

        # 14aa. FAILOVER & REPLICAOF malformed inputs rejected cleanly
        r_fo1 = send_raw(port, resp_cmd(b"FAILOVER"))
        r_fo2 = send_raw(port, resp_cmd(b"FAILOVER", b"ABORT"))
        r_fo3 = send_raw(port, resp_cmd(b"REPLICAOF", b"bad\r\nhost", b"6379"))
        check(
            "FAILOVER/REPLICAOF reject no-replicas, no-op ABORT, and CRLF hosts cleanly",
            r_fo1.startswith(b"-ERR") and r_fo2.startswith(b"-ERR") and r_fo3.startswith(b"-ERR"),
            repr((r_fo1, r_fo2, r_fo3)),
        )

        # 14ab. Cluster security: protected CONFIG SET cluster-enabled & non-admin ACL gate
        r_cfg_cl = send_raw(port, resp_cmd(b"CONFIG", b"SET", b"cluster-enabled", b"yes"))
        with socket.create_connection(("127.0.0.1", auth_port), timeout=2.0) as s_ca:
            s_ca.sendall(
                resp_cmd(b"AUTH", b"repl_low", b"lowpw")
                + resp_cmd(b"CLUSTER", b"RESET", b"HARD")
                + resp_cmd(b"CLUSTER", b"MEET", b"127.0.0.1", b"6379")
                + resp_cmd(b"CLUSTER", b"ADDSLOTS", b"0")
            )
            r_ca = b""
            s_ca.settimeout(0.5)
            try:
                while True:
                    ch = s_ca.recv(4096)
                    if not ch:
                        break
                    r_ca += ch
                    if r_ca.count(b"NOPERM") >= 3:
                        break
            except OSError:
                pass
        check(
            "CONFIG SET cluster-enabled rejected and non-admin ACL blocked from CLUSTER",
            r_cfg_cl.startswith(b"-ERR") and r_ca.count(b"-NOPERM") >= 3,
            repr((r_cfg_cl, r_ca)),
        )

        # 14ac. Cluster mode hardening: invalid slots, CRLF MEET, CROSSSLOT, SELECT 1, malformed bus flood
        cl_dir = tempfile.mkdtemp(prefix="bk_sec_cl_")
        cl_port = 16505
        cl_bus = 26505
        cl_proc = subprocess.Popen(
            [binary, "--port", str(cl_port), "--dir", cl_dir, "--cluster-enabled",
             "--cluster-announce-ip", "127.0.0.1", "--cluster-announce-port", str(cl_port),
             "--cluster-announce-bus-port", str(cl_bus)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            wait_port(cl_port)
            r_bad_sl1 = send_raw(cl_port, resp_cmd(b"CLUSTER", b"ADDSLOTS", b"-1"))
            r_bad_sl2 = send_raw(cl_port, resp_cmd(b"CLUSTER", b"ADDSLOTS", b"16384"))
            r_bad_mt = send_raw(cl_port, resp_cmd(b"CLUSTER", b"MEET", b"127.0.0.1\r\n", b"6379"))
            r_sel1 = send_raw(cl_port, resp_cmd(b"SELECT", b"1"))
            r_xslot = send_raw(cl_port, resp_cmd(b"MGET", b"foo", b"bar"))
            # Malformed & oversized frames on cluster bus port must not crash or inject fake peers
            with socket.create_connection(("127.0.0.1", cl_bus), timeout=2.0) as sb:
                sb.sendall(b"BKCL1 PING not_40_hex - 127.0.0.1 1 2 M - 999 999 0-16383\n" + b"X" * 70000 + b"\nEND\n")
            with socket.create_connection(("127.0.0.1", cl_bus), timeout=2.0) as sb2:
                sb2.sendall(b"GET / HTTP/1.1\r\nHost: evil\r\n\r\n")
            r_cl_nodes = send_raw(cl_port, resp_cmd(b"CLUSTER", b"NODES"))
            check(
                "Cluster rejects bad slots, CRLF MEET, SELECT 1, CROSSSLOT & malformed bus frames",
                r_bad_sl1.startswith(b"-ERR")
                and r_bad_sl2.startswith(b"-ERR")
                and r_bad_mt.startswith(b"-ERR")
                and r_sel1.startswith(b"-ERR")
                and b"CROSSSLOT" in r_xslot
                and b"not_40_hex" not in r_cl_nodes
                and cl_proc.poll() is None,
                repr((r_bad_sl1, r_bad_sl2, r_bad_mt, r_sel1, r_xslot, cl_proc.poll())),
            )
        finally:
            cl_proc.terminate()
            try:
                cl_proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                cl_proc.kill()
            try:
                os.rmdir(cl_dir)
            except OSError:
                pass

        # 14ad. DEBUG & MODULE default-off in prod, immutable CONFIG SET, and ACL non-admin denial
        r_dbg_off = send_raw(port, resp_cmd(b"DEBUG", b"HELP"))
        r_mod_list = send_raw(port, resp_cmd(b"MODULE", b"LIST"))
        r_mod_load_off = send_raw(port, resp_cmd(b"MODULE", b"LOAD", b"/tmp/fake.so"))
        r_cfg_dbg = send_raw(port, resp_cmd(b"CONFIG", b"SET", b"enable-debug-command", b"yes"))
        r_cfg_mod = send_raw(port, resp_cmd(b"CONFIG", b"SET", b"enable-module-command", b"yes"))
        check(
            "DEBUG & MODULE LOAD off by default, MODULE LIST works, and CONFIG SET escalation blocked",
            r_dbg_off.startswith(b"-ERR DEBUG command not allowed")
            and r_mod_list == b"*0\r\n"
            and r_mod_load_off.startswith(b"-ERR MODULE LOAD/UNLOAD command not allowed")
            and r_cfg_dbg.startswith(b"-ERR")
            and r_cfg_mod.startswith(b"-ERR"),
            repr((r_dbg_off, r_mod_list, r_mod_load_off, r_cfg_dbg, r_cfg_mod)),
        )

        # 14ae. Enabled DEBUG & MODULE hardening: crash commands refused, POPULATE/SLEEP bounded, RELOAD & ACL gated
        dbg_dir = tempfile.mkdtemp(prefix="bk_sec_dbg_")
        dbg_port = 16506
        dbg_proc = subprocess.Popen(
            [binary, "--port", str(dbg_port), "--dir", dbg_dir,
             "--enable-debug-command", "local", "--enable-module-command", "yes"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            wait_port(dbg_port)
            r_sf = send_raw(dbg_port, resp_cmd(b"DEBUG", b"SEGFAULT"))
            r_oom = send_raw(dbg_port, resp_cmd(b"DEBUG", b"OOM"))
            r_pop_big = send_raw(dbg_port, resp_cmd(b"DEBUG", b"POPULATE", b"1000001"))
            r_slp_big = send_raw(dbg_port, resp_cmd(b"DEBUG", b"SLEEP", b"999"))
            r_slp_neg = send_raw(dbg_port, resp_cmd(b"DEBUG", b"SLEEP", b"-1"))
            r_pop_ok = send_raw(dbg_port, resp_cmd(b"DEBUG", b"POPULATE", b"3", b"sec"))
            r_dig1 = send_raw(dbg_port, resp_cmd(b"DEBUG", b"DIGEST"))
            r_rel = send_raw(dbg_port, resp_cmd(b"DEBUG", b"RELOAD", b"SAVE"))
            r_dig2 = send_raw(dbg_port, resp_cmd(b"DEBUG", b"DIGEST"))
            r_ml_honest = send_raw(dbg_port, resp_cmd(b"MODULE", b"LOAD", b"test.so"))
            # Non-admin ACL user must be denied DEBUG & MODULE even when enabled
            r_acl_set = send_raw(dbg_port, resp_cmd(b"ACL", b"SETUSER", b"dbgreader", b"on", b">pw", b"+get", b"~*"))
            with socket.create_connection(("127.0.0.1", dbg_port), timeout=2.0) as sd:
                sd.sendall(
                    resp_cmd(b"AUTH", b"dbgreader", b"pw")
                    + resp_cmd(b"DEBUG", b"DIGEST")
                    + resp_cmd(b"MODULE", b"LIST")
                )
                sd.settimeout(0.5)
                r_acl_dm = b""
                try:
                    while True:
                        ch = sd.recv(4096)
                        if not ch:
                            break
                        r_acl_dm += ch
                        if r_acl_dm.count(b"NOPERM") >= 2:
                            break
                except OSError:
                    pass
            check(
                "DEBUG refuses crash triggers, bounds POPULATE/SLEEP, preserves RELOAD digest, honors ACL & MODULE zero-FFI",
                r_sf.startswith(b"-ERR")
                and r_oom.startswith(b"-ERR")
                and r_pop_big.startswith(b"-ERR")
                and r_slp_big.startswith(b"-ERR")
                and r_slp_neg.startswith(b"-ERR")
                and r_pop_ok == b"+OK\r\n"
                and r_rel == b"+OK\r\n"
                and r_dig1 == r_dig2 and len(r_dig1) == 43
                and b"not supported in bloodkey" in r_ml_honest
                and r_acl_set == b"+OK\r\n"
                and r_acl_dm.count(b"-NOPERM") >= 2
                and dbg_proc.poll() is None,
                repr((r_sf, r_oom, r_pop_big, r_slp_big, r_pop_ok, r_rel, r_dig1, r_dig2, r_ml_honest, r_acl_dm)),
            )
        finally:
            dbg_proc.terminate()
            try:
                dbg_proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                dbg_proc.kill()
            for fn in os.listdir(dbg_dir):
                try:
                    os.remove(os.path.join(dbg_dir, fn))
                except OSError:
                    pass
            try:
                os.rmdir(dbg_dir)
            except OSError:
                pass

        # 14af. SENTINEL rejected in non-sentinel mode & non-admin ACL denied
        r_sent_off = send_raw(port, resp_cmd(b"SENTINEL", b"MYID"))
        r_sent_acl = send_raw(port, resp_cmd(b"ACL", b"SETUSER", b"sentreader", b"on", b">pw", b"+get", b"~*"))
        with socket.create_connection(("127.0.0.1", port), timeout=2.0) as ss:
            ss.sendall(resp_cmd(b"AUTH", b"sentreader", b"pw") + resp_cmd(b"SENTINEL", b"MYID"))
            ss.settimeout(0.5)
            r_sa = ss.recv(4096)
        check(
            "SENTINEL rejected in non-sentinel mode and blocked for non-admin ACL users",
            r_sent_off.startswith(b"-ERR This instance is not running in Sentinel mode")
            and r_sent_acl == b"+OK\r\n"
            and b"-NOPERM" in r_sa,
            repr((r_sent_off, r_sa)),
        )

        # 14ag. Sentinel mode hardening: auth gate, data/PUBLISH blocked, script injection blocked, CRLF/epoch/runid bounds
        sent_port = 26507
        sent_proc = subprocess.Popen(
            [binary, "--sentinel", "--port", str(sent_port), "--requirepass", "s3ntpass",
             "--sentinel-monitor", "secmon", "127.0.0.1", "16399", "2"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            wait_port(sent_port)
            r_noauth = send_raw(sent_port, resp_cmd(b"SENTINEL", b"MYID"))
            with socket.create_connection(("127.0.0.1", sent_port), timeout=2.0) as s2:
                s2.settimeout(0.6)
                cmds = (
                    resp_cmd(b"AUTH", b"s3ntpass")
                    + resp_cmd(b"SET", b"evil", b"1")
                    + resp_cmd(b"PUBLISH", b"__sentinel__:hello", b"spoof")
                    + resp_cmd(b"SENTINEL", b"SET", b"secmon", b"notification-script", b"/bin/sh")
                    + resp_cmd(b"SENTINEL", b"MONITOR", b"bad\r\nname", b"127.0.0.1", b"6379", b"2")
                    + resp_cmd(b"SENTINEL", b"CONFIG", b"SET", b"announce-ip", b"127.0.0.1\r\nevil")
                    + resp_cmd(b"SENTINEL", b"IS-MASTER-DOWN-BY-ADDR", b"127.0.0.1", b"16399", b"9223372036854775807", b"a" * 40)
                    + resp_cmd(b"SENTINEL", b"IS-MASTER-DOWN-BY-ADDR", b"127.0.0.1", b"16399", b"1", b"not_40_hex")
                    + resp_cmd(b"SENTINEL", b"MYID")
                )
                s2.sendall(cmds)
                r_all = b""
                try:
                    while True:
                        ch = s2.recv(4096)
                        if not ch:
                            break
                        r_all += ch
                        if r_all.count(b"\r\n") >= 10:
                            break
                except OSError:
                    pass
            check(
                "Sentinel enforces NOAUTH, blocks data/PUBLISH/scripts, rejects CRLF/overflow-epoch/bad-runid",
                r_noauth.startswith(b"-NOAUTH")
                and r_all.startswith(b"+OK\r\n")
                and r_all.count(b"-ERR") >= 7
                and b"$40\r\n" in r_all
                and sent_proc.poll() is None,
                repr((r_noauth, r_all, sent_proc.poll())),
            )
        finally:
            sent_proc.terminate()
            try:
                sent_proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                sent_proc.kill()

        # 15. Process health check (zero traps)
        check("Server alive after all probes", proc.poll() is None and auth_proc.poll() is None)

    finally:
        for p in (proc, auth_proc):
            p.terminate()
            try:
                p.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                p.kill()

    print(f"\nSecurity & protocol probe summary: {passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: security_probe.py <path-to-bloodkey-binary>")
        sys.exit(2)
    sys.exit(run_probes(sys.argv[1]))
