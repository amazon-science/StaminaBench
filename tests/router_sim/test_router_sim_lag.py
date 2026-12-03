"""Link bundles (lag) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_lag_both_always_fifo():
    # P1 and P2 are bundled. At tick 0 P1 takes #1, the first of both queues in queue order (P2's queue is empty);
    # P2 then takes #2 from P1's queue: #2 leaves it, P2 is its out port and P2's taken grows. At tick 1 P1 is busy and
    # P2 takes #3, which entered P1's queue in the forwarding step. BOND P2 P3 fails, as P2 is in a bundle; UNBOND
    # names the second port and writes the first port first.
    spec = spec_of(features={"lag": {"share": "BOTH", "when": "ALWAYS"}})
    out = run(spec, """
        BOND at=0 port=P1 with=P2
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        BOND at=1 port=P2 with=P3
        UNBOND at=3 port=P2
        END at=5
    """)
    assert out == [
        "0 BONDED P1 P2", "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P3 10.0.0.1 200", "0 ARRIVE #2 P3 10.0.0.2 100", "0 ARRIVE #3 P3 10.0.0.3 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1", "0 SEND P2 #2",
        "1 SENT P2 #2", "1 BOND_FAILED P2 P3", "1 FORWARD #3 P1", "1 SEND P2 #3",
        "2 SENT P1 #1", "2 SENT P2 #3",
        "3 UNBONDED P1 P2",
        "END 5",
        "PACKET #1 SENT P3 P1 2 0", "PACKET #2 SENT P3 P2 1 0", "PACKET #3 SENT P3 P2 2 1",
        "PORT P1 0 1 200 0 2 - 0", "PORT P2 0 2 200 0 2 - 2", "PORT P3 3 0 0 0 0 - 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_lag_oneway_empty_priority():
    # BOND P2 P1: P2 is the first port, so only P2 takes from P1's queue, and under EMPTY only when its own queue is
    # empty. Tick 0: P1 takes #2 (priority 1) of its own queue; P2 has #3 in its own queue and takes it. Tick 1: P1
    # takes #1 (priority 2, before #4 in queue order); P2's queue is empty, so it takes #4 from P1's queue.
    spec = spec_of(fwd=4, policy="PRIORITY", features={"lag": {"share": "ONEWAY", "when": "EMPTY"}})
    out = run(spec, """
        BOND at=0 port=P2 with=P1
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=1
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=3
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        END at=6
    """)
    assert out == [
        "0 BONDED P2 P1", "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2",
        "0 ARRIVE #1 P3 10.0.0.1 200", "0 ARRIVE #2 P3 10.0.0.2 100", "0 ARRIVE #3 P3 20.0.0.1 100",
        "0 ARRIVE #4 P3 10.0.0.3 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P2", "0 FORWARD #4 P1",
        "0 SEND P1 #2", "0 SEND P2 #3",
        "1 SENT P1 #2", "1 SENT P2 #3", "1 SEND P1 #1", "1 SEND P2 #4",
        "2 SENT P2 #4",
        "3 SENT P1 #1",
        "END 6",
        "PACKET #1 SENT P3 P1 3 1", "PACKET #2 SENT P3 P1 1 0", "PACKET #3 SENT P3 P2 1 0",
        "PACKET #4 SENT P3 P2 2 1",
        "PORT P1 0 2 300 0 3 P2 0", "PORT P2 0 2 200 0 2 P1 1", "PORT P3 4 0 0 0 0 - 0",
        "ROUTE 10.0.0.0/8 P1 3", "ROUTE 20.0.0.0/8 P2 1",
    ]


def test_lag_down_member_and_failures():
    # P1 is DOWN, its queue keeps its packets, and the route to it is kept: #1 and #2 enter P1's queue and P2, its
    # partner, sends both, one per tick. BOND with the same port twice, with a port that the router lacks, and with
    # a port that is in a bundle fail, and so does UNBOND of a port in no bundle.
    spec = spec_of(features={"linkdown": {"queue": "KEEP", "routes": "KEEP"},
                             "lag": {"share": "BOTH", "when": "ALWAYS"}})
    out = run(spec, """
        BOND at=0 port=P3 with=P3
        BOND at=0 port=P1 with=P4
        BOND at=0 port=P1 with=P2
        BOND at=0 port=P3 with=P1
        UNBOND at=0 port=P3
        ROUTE at=0 net=10.0.0.0/8 port=P1
        DOWN at=0 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        END at=4
    """)
    assert out == [
        "0 BOND_FAILED P3 P3", "0 BOND_FAILED P1 P4", "0 BONDED P1 P2", "0 BOND_FAILED P3 P1",
        "0 UNBOND_FAILED P3", "0 ROUTE_SET 10.0.0.0/8 P1", "0 LINK_DOWN P1",
        "0 ARRIVE #1 P3 10.0.0.1 100", "0 ARRIVE #2 P3 10.0.0.2 100", "0 FORWARD #1 P1", "0 FORWARD #2 P1",
        "0 SEND P2 #1",
        "1 SENT P2 #1", "1 SEND P2 #2",
        "2 SENT P2 #2",
        "END 4",
        "PACKET #1 SENT P3 P2 1 0", "PACKET #2 SENT P3 P2 2 1",
        "PORT P1 0 0 0 0 0 4 P2 0", "PORT P2 0 2 200 0 2 0 P1 2", "PORT P3 2 0 0 0 0 0 - 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_lag_smoke_and_witnesses():
    smoke(["lag", "linkdown", "shaper", "pause", "preempt", "sleep", "noise", "gap", "drain", "llq", "roundrobin",
           "wrr", "drr", "fairsrc", "cutthrough", "fragment", "mirror"], n_specs=10, n_workloads=10)
    found = witnessed_changes("lag")
    assert found.get("add", 0) >= 8, found
    assert found.get("Both ports of a bundle", 0) + found.get("Only the first port of a bundle", 0) >= 6, found
    assert found.get("A port of a bundle", 0) >= 6, found
