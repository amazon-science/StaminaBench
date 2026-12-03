"""Address translation (nat) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def nat(full="DROP", inbound="ANY", size=2, idle=3, **extra):
    return spec_of(features={"nat": {"size": size, "idle": idle, "full": full, "inbound": inbound}, **extra})


def test_drop_when_pool_is_full_and_expiry():
    # P2 is outside. #1 and #2 take the free pool addresses .1 and .2 (smallest first). At 1, #3 (10.0.0.3) finds no
    # free address: NOPOOL, out port P2. #4 reuses the mapping of 10.0.0.1 (last use 1). At 2, #5 goes to the pool
    # address .2 in use: translated back to 10.0.0.2 (last use 2) and routed to P1, an inside port. #6 goes to
    # 100.64.0.3, no pool address of a pool of 2: it keeps it, takes the default route to P2, and its source
    # 8.8.8.8 finds no free address: NOPOOL. With idle 3 a mapping ends in the tally step when its last use is t - 2
    # or earlier: .1 (last 1) at 3, .2 (last 2) at 4. At 5 #7 (10.0.0.3) takes .1, the smallest free address again.
    # The second OUTSIDE for P2 and the INSIDE for P4 (the router has 3 ports) fail; INSIDE P2 at 6 succeeds.
    out = run(nat(), """
        ROUTE at=0 net=0.0.0.0/0 port=P2
        ROUTE at=0 net=10.0.0.0/8 port=P1
        OUTSIDE at=0 port=P2
        OUTSIDE at=0 port=P2
        PACKET at=0 in=P1 src=10.0.0.1 dst=8.8.8.8 size=100 prio=2
        PACKET at=0 in=P1 src=10.0.0.2 dst=8.8.8.8 size=100 prio=2
        PACKET at=1 in=P1 src=10.0.0.3 dst=8.8.8.8 size=100 prio=2
        PACKET at=1 in=P1 src=10.0.0.1 dst=9.9.9.9 size=100 prio=2
        PACKET at=2 in=P2 src=8.8.8.8 dst=100.64.0.2 size=100 prio=2
        PACKET at=2 in=P2 src=8.8.8.8 dst=100.64.0.3 size=100 prio=2
        PACKET at=5 in=P1 src=10.0.0.3 dst=8.8.8.8 size=100 prio=2
        INSIDE at=6 port=P4
        INSIDE at=6 port=P2
        END at=7
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P2", "0 ROUTE_SET 10.0.0.0/8 P1", "0 NAT_OUTSIDE P2", "0 NAT_FAILED P2",
        "0 ARRIVE #1 P1 8.8.8.8 100", "0 ARRIVE #2 P1 8.8.8.8 100",
        "0 NAT #1 100.64.0.1", "0 FORWARD #1 P2", "0 NAT #2 100.64.0.2", "0 FORWARD #2 P2", "0 SEND P2 #1",
        "1 SENT P2 #1", "1 ARRIVE #3 P1 8.8.8.8 100", "1 ARRIVE #4 P1 9.9.9.9 100", "1 DROP #3 NOPOOL",
        "1 NAT #4 100.64.0.1", "1 FORWARD #4 P2", "1 SEND P2 #2",
        "2 SENT P2 #2", "2 ARRIVE #5 P2 100.64.0.2 100", "2 ARRIVE #6 P2 100.64.0.3 100", "2 UNNAT #5 10.0.0.2",
        "2 FORWARD #5 P1", "2 DROP #6 NOPOOL", "2 SEND P1 #5", "2 SEND P2 #4",
        "3 SENT P1 #5", "3 SENT P2 #4", "3 UNMAP 100.64.0.1",
        "4 UNMAP 100.64.0.2",
        "5 ARRIVE #7 P1 8.8.8.8 100", "5 NAT #7 100.64.0.1", "5 FORWARD #7 P2", "5 SEND P2 #7",
        "6 SENT P2 #7", "6 NAT_FAILED P4", "6 NAT_INSIDE P2",
        "END 7",
        "PACKET #1 SENT P1 P2 1 0", "PACKET #2 SENT P1 P2 2 1", "PACKET #3 DROPPED P1 P2 1 0",
        "PACKET #4 SENT P1 P2 3 1", "PACKET #5 SENT P2 P1 3 0", "PACKET #6 DROPPED P2 P2 2 0",
        "PACKET #7 SENT P1 P2 6 0",
        "PORT P1 5 1 100 0 1 0", "PORT P2 2 4 400 2 4 4", "PORT P3 0 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P2 6", "ROUTE 10.0.0.0/8 P1 1",
        "MAPPING 100.64.0.1 10.0.0.3 5",
    ]


def test_oldest_and_inbound_outside():
    # Pool of 2, idle 5. #1 takes .1 at 0, #2 takes .2 at 1. At 2, #3 arrives on the inside port P3: with inbound
    # OUTSIDE it is not translated back, takes the default route to the outside port P2, and its source 8.8.8.8 needs
    # a mapping: the pool is full, so the mapping with the earliest last use, .1 (0), ends and goes to 8.8.8.8. #4
    # arrives on the outside port P2 and is translated back to 10.0.0.2 (.2 last use 2). At 3, 10.0.0.1 lost its
    # mapping: .1 and .2 both have the last use 2, so the smaller pool address .1 ends and goes to 10.0.0.1.
    out = run(nat(full="OLDEST", inbound="OUTSIDE", idle=5), """
        ROUTE at=0 net=0.0.0.0/0 port=P2
        ROUTE at=0 net=10.0.0.0/8 port=P1
        OUTSIDE at=0 port=P2
        PACKET at=0 in=P1 src=10.0.0.1 dst=8.8.8.8 size=100 prio=2
        PACKET at=1 in=P1 src=10.0.0.2 dst=8.8.8.8 size=100 prio=2
        PACKET at=2 in=P3 src=8.8.8.8 dst=100.64.0.1 size=100 prio=2
        PACKET at=2 in=P2 src=8.8.8.8 dst=100.64.0.2 size=100 prio=2
        PACKET at=3 in=P1 src=10.0.0.1 dst=8.8.8.8 size=100 prio=2
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P2", "0 ROUTE_SET 10.0.0.0/8 P1", "0 NAT_OUTSIDE P2", "0 ARRIVE #1 P1 8.8.8.8 100",
        "0 NAT #1 100.64.0.1", "0 FORWARD #1 P2", "0 SEND P2 #1",
        "1 SENT P2 #1", "1 ARRIVE #2 P1 8.8.8.8 100", "1 NAT #2 100.64.0.2", "1 FORWARD #2 P2", "1 SEND P2 #2",
        "2 SENT P2 #2", "2 ARRIVE #3 P3 100.64.0.1 100", "2 ARRIVE #4 P2 100.64.0.2 100", "2 UNMAP 100.64.0.1",
        "2 NAT #3 100.64.0.1", "2 FORWARD #3 P2", "2 UNNAT #4 10.0.0.2", "2 FORWARD #4 P1", "2 SEND P1 #4",
        "2 SEND P2 #3",
        "3 SENT P1 #4", "3 SENT P2 #3", "3 ARRIVE #5 P1 8.8.8.8 100", "3 UNMAP 100.64.0.1", "3 NAT #5 100.64.0.1",
        "3 FORWARD #5 P2", "3 SEND P2 #5",
        "4 SENT P2 #5",
        "END 5",
        "PACKET #1 SENT P1 P2 1 0", "PACKET #2 SENT P1 P2 2 0", "PACKET #3 SENT P3 P2 3 0",
        "PACKET #4 SENT P2 P1 3 0", "PACKET #5 SENT P1 P2 4 0",
        "PORT P1 3 1 100 0 1 0", "PORT P2 1 4 400 0 4 4", "PORT P3 1 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P2 4", "ROUTE 10.0.0.0/8 P1 1",
        "MAPPING 100.64.0.1 10.0.0.1 3", "MAPPING 100.64.0.2 10.0.0.2 2",
    ]


def test_fragments_are_translated_one_by_one():
    # MTU 100 at the outside port P2, EVEN pieces: #1 of 250 bytes is split into 84, 83 and 83 bytes first
    # (fragments #2 and #3 keep the source 10.0.0.1), then each piece asks to enter the queue and is translated on
    # its own: #1 makes the mapping .1, #2 and #3 take it. Idle 3: the mapping (last use 0) ends in the tally step of
    # tick 2.
    spec = nat(fragment={"pieces": "EVEN"})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P2
        OUTSIDE at=0 port=P2
        MTU at=0 port=P2 mtu=100
        PACKET at=0 in=P1 src=10.0.0.1 dst=8.8.8.8 size=250 prio=2
        END at=4
    """)
    assert out[:19] == [
        "0 ROUTE_SET 0.0.0.0/0 P2", "0 NAT_OUTSIDE P2", "0 MTU_SET P2 100", "0 ARRIVE #1 P1 8.8.8.8 250",
        "0 FRAGMENT #1 3", "0 NAT #1 100.64.0.1", "0 FORWARD #1 P2", "0 NAT #2 100.64.0.1", "0 FORWARD #2 P2",
        "0 NAT #3 100.64.0.1", "0 FORWARD #3 P2", "0 SEND P2 #1",
        "1 SENT P2 #1", "1 SEND P2 #2",
        "2 SENT P2 #2", "2 SEND P2 #3", "2 UNMAP 100.64.0.1",
        "3 SENT P2 #3",
        "END 4",
    ]
    assert "PORT P2 0 3 250 0 3 3 100 1" in out


def test_nat_smoke_and_witnesses():
    smoke(["nat", "ttl", "linkdown", "fragment", "mirror", "multicast", "arp", "spill", "local", "acl", "rpf",
           "flowstats", "backpressure"], n_specs=8, n_workloads=8)
    found = witnessed_changes("nat")
    assert found.get("add", 0) >= 7, found
    assert sum(n for k, n in found.items() if k.startswith("When no pool address is free")) >= 7, found
    assert found.get("Only the packets whose in port is an outside port", 0) + found.get("The packets", 0) >= 7, found
    assert found.get("The pool of address translation", 0) >= 6, found
    assert found.get("A mapping of address translation", 0) >= 6, found
