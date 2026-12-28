#!/usr/bin/env python3
"""Live 6-node (3 Primaries + 3 Replicas) Valkey Cluster conformance suite for bloodkey:
- Cluster formation via CLUSTER MEET, ADDSLOTSRANGE (0..16383), REPLICATE & gossip convergence
- MOVED redirects, {hash_tag} co-location, CROSSSLOT rejection, READONLY replica reads
- Live valkey-py ValkeyCluster client routing (when valkey-py is installed)
- Live zero-downtime slot migration (IMPORTING/MIGRATING/MIGRATE/ASK/ASKING/SETSLOT NODE)
- Primary SIGKILL -> gossip FAIL detection -> quorum replica election -> automatic slot takeover
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from multinode_suite import RawClient, parse_info, start_node, stop_procs, wait_until


def crc16_xmodem(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def key_slot(key: str) -> int:
    kb = key.encode()
    s = kb.find(b"{")
    if s >= 0:
        e = kb.find(b"}", s + 1)
        if e > s + 1:
            return crc16_xmodem(kb[s + 1 : e]) & 16383
    return crc16_xmodem(kb) & 16383


def run_cluster_suite(binary: str) -> int:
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

    # Shared 6-node cluster fixture (ports 17201..17206, bus ports 27201..27206)
    tmpdir = tempfile.mkdtemp(prefix="bk_cluster_")
    ports = [17201, 17202, 17203, 17204, 17205, 17206]
    procs: list[subprocess.Popen] = []
    clients: list[RawClient] = []
    node_ids: list[str] = []

    try:
        for idx, p in enumerate(ports):
            ndir = os.path.join(tmpdir, f"n{idx}")
            os.makedirs(ndir, exist_ok=True)
            procs.append(start_node(
                binary,
                [
                    "--port", str(p),
                    "--dir", ndir,
                    "--cluster-enabled",
                    "--cluster-node-timeout", "1000",
                    "--cluster-announce-ip", "127.0.0.1",
                    "--cluster-announce-port", str(p),
                    "--cluster-announce-bus-port", str(p + 10000),
                ],
                p,
            ))
            clients.append(RawClient("127.0.0.1", p))
            nid = clients[-1].cmd("CLUSTER", "MYID").decode()
            assert len(nid) == 40
            node_ids.append(nid)

        def test_bootstrap_and_gossip() -> None:
            # Assign 16,384 slots across 3 primaries (0, 1, 2)
            assert clients[0].cmd("CLUSTER", "ADDSLOTSRANGE", "0", "5460") == "OK"
            assert clients[1].cmd("CLUSTER", "ADDSLOTSRANGE", "5461", "10922") == "OK"
            assert clients[2].cmd("CLUSTER", "ADDSLOTSRANGE", "10923", "16383") == "OK"
            # MEET all nodes to node 0; gossip propagates full 6-node mesh
            for i in range(1, 6):
                assert clients[i].cmd("CLUSTER", "MEET", "127.0.0.1", str(ports[0])) == "OK"

            wait_until(
                lambda: all(
                    parse_info(c.cmd("CLUSTER", "INFO")).get("cluster_known_nodes") == "6"
                    and parse_info(c.cmd("CLUSTER", "INFO")).get("cluster_state") == "ok"
                    and parse_info(c.cmd("CLUSTER", "INFO")).get("cluster_slots_assigned") == "16384"
                    for c in clients
                ),
                timeout=10.0,
                msg="6-node cluster gossip did not converge to cluster_state:ok",
            )

            # Attach 3 replicas: node 3 -> node 0, node 4 -> node 1, node 5 -> node 2
            for r_idx, m_idx in [(3, 0), (4, 1), (5, 2)]:
                assert clients[r_idx].cmd("CLUSTER", "REPLICATE", node_ids[m_idx]) == "OK"

            wait_until(
                lambda: all(
                    parse_info(clients[r].cmd("INFO")).get("master_link_status") == "up"
                    for r in (3, 4, 5)
                )
                and len(clients[0].cmd("CLUSTER", "SLOTS")) == 3
                and all(len(entry) >= 4 for entry in clients[0].cmd("CLUSTER", "SLOTS")),
                timeout=10.0,
                msg="replicas did not attach and gossip into CLUSTER SLOTS",
            )

            # Verify CLUSTER KEYSLOT, CLUSTER SHARDS, CLUSTER NODES, INFO cluster
            assert clients[0].cmd("CLUSTER", "KEYSLOT", "foo") == 12182
            shards = clients[0].cmd("CLUSTER", "SHARDS")
            assert len(shards) == 3, shards
            nodes_txt = clients[0].cmd("CLUSTER", "NODES").decode()
            assert len([ln for ln in nodes_txt.splitlines() if ln.strip()]) == 6
            info_c = parse_info(clients[0].cmd("INFO"))
            assert info_c.get("cluster_enabled") == "1" and info_c.get("cluster_state") == "ok"

        def test_routing_moved_crossslot_readonly() -> None:
            # Find a key in slot 0..5460 (Primary 0) and a key in slot 5461..10922 (Primary 1)
            k0 = next(f"k0:{i}" for i in range(1000) if 0 <= key_slot(f"k0:{i}") <= 5460)
            k1 = next(f"k1:{i}" for i in range(1000) if 5461 <= key_slot(f"k1:{i}") <= 10922)
            k2 = next(f"k2:{i}" for i in range(1000) if 10923 <= key_slot(f"k2:{i}") <= 16383)

            # Direct write to owner succeeds
            assert clients[0].cmd("SET", k0, "on-p0") == "OK"
            assert clients[1].cmd("SET", k1, "on-p1") == "OK"
            assert clients[2].cmd("SET", k2, "on-p2") == "OK"

            # Asking Primary 0 for Primary 1's key returns exact -MOVED <slot> 127.0.0.1:<p1>
            try:
                clients[0].cmd("GET", k1)
                raise AssertionError("expected MOVED redirect")
            except RuntimeError as e:
                assert str(e) == f"MOVED {key_slot(k1)} 127.0.0.1:{ports[1]}", str(e)

            # CROSSSLOT rejected on multi-key spanning different slots
            try:
                clients[0].cmd("MGET", k0, k1)
                raise AssertionError("expected CROSSSLOT error")
            except RuntimeError as e:
                assert "CROSSSLOT" in str(e), str(e)

            # Hash-tag co-located multi-key succeeds on owning shard
            tag = next(f"t{i}" for i in range(1000) if 0 <= key_slot(f"{{t{i}}}:a") <= 5460)
            assert clients[0].cmd("MSET", f"{{{tag}}}:a", "va", f"{{{tag}}}:b", "vb") == "OK"
            assert clients[0].cmd("MGET", f"{{{tag}}}:a", f"{{{tag}}}:b") == [b"va", b"vb"]

            # SELECT 1 rejected in cluster mode
            try:
                clients[0].cmd("SELECT", "1")
                raise AssertionError("expected SELECT error in cluster mode")
            except RuntimeError as e:
                assert "SELECT" in str(e), str(e)

            # Replica without READONLY redirects with MOVED; with READONLY serves local read!
            assert clients[0].cmd("WAIT", "1", "5000") == 1
            try:
                clients[3].cmd("GET", k0)
                raise AssertionError("expected MOVED on replica without READONLY")
            except RuntimeError as e:
                assert str(e).startswith(f"MOVED {key_slot(k0)} "), str(e)
            assert clients[3].cmd("READONLY") == "OK"
            assert clients[3].cmd("GET", k0) == b"on-p0"
            assert clients[3].cmd("READWRITE") == "OK"

        def test_valkey_py_cluster_client() -> None:
            try:
                import valkey  # type: ignore
                from valkey.cluster import ValkeyCluster  # type: ignore
            except Exception:
                print("  SKIP  valkey-py ValkeyCluster client (valkey package not installed in this python)")
                return
            vc = ValkeyCluster(host="127.0.0.1", port=ports[0])
            try:
                for i in range(60):
                    vc.set(f"vc:key:{i}", f"val-{i}")
                for i in range(60):
                    assert vc.get(f"vc:key:{i}") == f"val-{i}".encode()
                vc.mset({"{batch}:1": "a", "{batch}:2": "b", "{batch}:3": "c"})
                assert vc.mget("{batch}:1", "{batch}:2", "{batch}:3") == [b"a", b"b", b"c"]
            finally:
                vc.close()

        def test_live_slot_migration_and_ask() -> None:
            # Pick a key in slot owned by Primary 0 and migrate its slot to Primary 1
            mkey = next(f"migkey:{i}" for i in range(1000) if 100 <= key_slot(f"migkey:{i}") <= 500)
            mslot = key_slot(mkey)
            mkey_new = f"{{{mkey}}}:fresh"
            assert key_slot(mkey_new) == mslot

            assert clients[0].cmd("SET", mkey, "moving-value") == "OK"
            assert clients[0].cmd("CLUSTER", "COUNTKEYSINSLOT", str(mslot)) >= 1
            slot_keys = clients[0].cmd("CLUSTER", "GETKEYSINSLOT", str(mslot), "100")
            assert mkey.encode() in slot_keys

            # 1. Mark slot IMPORTING on Primary 1, MIGRATING on Primary 0
            assert clients[1].cmd("CLUSTER", "SETSLOT", str(mslot), "IMPORTING", node_ids[0]) == "OK"
            assert clients[0].cmd("CLUSTER", "SETSLOT", str(mslot), "MIGRATING", node_ids[1]) == "OK"

            # 2. Existing key still readable on Primary 0; missing key returns -ASK to Primary 1!
            assert clients[0].cmd("GET", mkey) == b"moving-value"
            try:
                clients[0].cmd("GET", mkey_new)
                raise AssertionError("expected ASK redirect for missing key in migrating slot")
            except RuntimeError as e:
                assert str(e) == f"ASK {mslot} 127.0.0.1:{ports[1]}", str(e)

            # 3. ASKING + SET on importing Primary 1 succeeds
            assert clients[1].cmd("ASKING") == "OK"
            assert clients[1].cmd("SET", mkey_new, "created-on-dst") == "OK"

            # 4. MIGRATE all keys in slot from Primary 0 -> Primary 1 (uses RESTORE-ASKING!)
            for sk in slot_keys:
                assert clients[0].cmd("MIGRATE", "127.0.0.1", str(ports[1]), sk, "0", "3000", "REPLACE") == "OK"
            assert clients[0].cmd("CLUSTER", "COUNTKEYSINSLOT", str(mslot)) == 0

            # 5. Finalize slot ownership on Primary 1 (and Primary 0); gossip spreads to all nodes
            assert clients[1].cmd("CLUSTER", "SETSLOT", str(mslot), "NODE", node_ids[1]) == "OK"
            assert clients[0].cmd("CLUSTER", "SETSLOT", str(mslot), "NODE", node_ids[1]) == "OK"

            assert clients[1].cmd("GET", mkey) == b"moving-value"
            assert clients[1].cmd("GET", mkey_new) == b"created-on-dst"
            # Primary 0 now redirects with -MOVED to Primary 1
            try:
                clients[0].cmd("GET", mkey)
                raise AssertionError("expected MOVED after SETSLOT NODE")
            except RuntimeError as e:
                assert str(e) == f"MOVED {mslot} 127.0.0.1:{ports[1]}", str(e)

        def test_automatic_primary_crash_failover() -> None:
            # Write a key to Primary 0 (slot 0..99, not migrated) and WAIT for Replica 3
            fkey = next(f"failover:{i}" for i in range(1000) if 0 <= key_slot(f"failover:{i}") <= 99)
            fslot = key_slot(fkey)
            assert clients[0].cmd("SET", fkey, "survives-kill") == "OK"
            assert clients[0].cmd("WAIT", "1", "5000") == 1

            # Hard-kill Primary 0 with SIGKILL!
            procs[0].kill()
            procs[0].wait(timeout=3.0)

            # Wait for gossip FAIL detection (>1000ms) + quorum election (Primaries 1 & 2 vote for Replica 3!)
            wait_until(
                lambda: clients[3].cmd("ROLE")[0] == b"master"
                and parse_info(clients[1].cmd("CLUSTER", "INFO")).get("cluster_state") == "ok",
                timeout=10.0,
                msg="Replica 3 did not win quorum election and restore cluster_state:ok",
            )

            # Replica 3 (now Primary!) serves old data AND accepts new writes for slot fslot
            assert clients[3].cmd("GET", fkey) == b"survives-kill"
            assert clients[3].cmd("SET", fkey, "post-failover-write") == "OK"
            assert clients[3].cmd("GET", fkey) == b"post-failover-write"

            # Peer Primary 1 redirects fkey with -MOVED to newly promoted node 3 (port 17204)!
            try:
                clients[1].cmd("GET", fkey)
                raise AssertionError("expected MOVED to promoted replica 3")
            except RuntimeError as e:
                assert str(e) == f"MOVED {fslot} 127.0.0.1:{ports[3]}", str(e)

        run_case("6-node Cluster bootstrap (MEET, ADDSLOTSRANGE 0..16383, REPLICATE, gossip convergence)", test_bootstrap_and_gossip)
        run_case("Slot routing (MOVED, CROSSSLOT, {hash_tag} multi-key, SELECT guard, READONLY replica)", test_routing_moved_crossslot_readonly)
        run_case("valkey-py ValkeyCluster auto-routing client compatibility", test_valkey_py_cluster_client)
        run_case("Live zero-downtime slot migration (IMPORTING/MIGRATING/ASK/ASKING/MIGRATE/SETSLOT NODE)", test_live_slot_migration_and_ask)
        run_case("Primary SIGKILL -> gossip FAIL -> quorum replica election -> automatic slot takeover", test_automatic_primary_crash_failover)
    finally:
        for c in clients:
            c.close()
        stop_procs(procs)
        shutil.rmtree(tmpdir, ignore_errors=True)

    print(f"\nValkey Cluster 6-node summary: {passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"usage: {sys.argv[0]} <path-to-bloodkey-binary>", file=sys.stderr)
        sys.exit(2)
    sys.exit(run_cluster_suite(sys.argv[1]))
