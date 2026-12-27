#!/usr/bin/env python3
"""Generate CONFORMANCE.md by comparing bloodkey's live COMMAND LIST against
Valkey's out-of-tree BSD-3-Clause src/commands/*.json metadata."""
import glob
import json
import os
import socket
import subprocess
import sys
import time
from collections import defaultdict


def query_command_list(port: int) -> set[str]:
    with socket.create_connection(("127.0.0.1", port), timeout=2.0) as s:
        s.sendall(b"*2\r\n$7\r\nCOMMAND\r\n$4\r\nLIST\r\n")
        buf = b""
        s.settimeout(0.5)
        try:
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
        except socket.timeout:
            pass
    lines = buf.split(b"\r\n")
    cmds = set()
    i = 1
    while i + 1 < len(lines):
        if lines[i].startswith(b"$"):
            cmds.add(lines[i + 1].decode("utf-8", errors="replace").lower())
            i += 2
        else:
            i += 1
    return cmds


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: parity_report.py <bloodkey-bin> <valkey-checkout-dir> [out-md]")
        return 2
    binary = sys.argv[1]
    valkey_dir = sys.argv[2]
    out_md = sys.argv[3] if len(sys.argv) > 3 else None

    port = 16581
    proc = subprocess.Popen([binary, "--port", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)
        implemented = query_command_list(port)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            proc.kill()

    groups: dict[str, tuple[list[str], list[str]]] = defaultdict(lambda: ([], []))
    total_top = 0
    total_impl = 0

    for path in sorted(glob.glob(os.path.join(valkey_dir, "src", "commands", "*.json"))):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for name, meta in data.items():
            # Count top-level commands (skip container subcommand entries that carry 'container')
            if "container" in meta:
                continue
            cname = name.lower()
            grp = meta.get("group", "other")
            total_top += 1
            if cname in implemented:
                groups[grp][0].append(cname)
                total_impl += 1
            else:
                groups[grp][1].append(cname)

    lines = [
        "# Valkey API Conformance Matrix",
        "",
        f"Auto-generated against upstream `valkey-io/valkey` `src/commands/*.json` (fetched out-of-tree).",
        "",
        f"**Overall top-level command coverage:** `{total_impl} / {total_top}` ({(100.0 * total_impl / max(1, total_top)):.1f}%)",
        "",
        "| Command Group | Implemented | Total | Coverage | Implemented Commands |",
        "| :--- | :---: | :---: | :---: | :--- |",
    ]
    for grp in sorted(groups.keys()):
        impl_list, miss_list = groups[grp]
        tot = len(impl_list) + len(miss_list)
        pct = 100.0 * len(impl_list) / max(1, tot)
        shown = ", ".join(f"`{c.upper()}`" for c in sorted(impl_list)) if impl_list else "—"
        lines.append(f"| `{grp}` | {len(impl_list)} | {tot} | {pct:.0f}% | {shown} |")
    lines.append("")
    report = "\n".join(lines)
    if out_md:
        with open(out_md, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"Wrote {out_md} ({total_impl}/{total_top} top-level commands implemented)")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
