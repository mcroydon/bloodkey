#!/usr/bin/env python3
"""Black-box RESP2/RESP3 protocol conformance and security/CVE wire probe for bloodkey."""
import socket
import subprocess
import sys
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

        # 14. Process health check (zero traps)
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
