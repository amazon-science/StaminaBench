"""Backpressure on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

SLOT_WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    ROUTE at=0 net=20.0.0.0/8 port=P2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.2 size=100 prio=2
    END at=6
"""


def backpressure(high=200, slot="USED", order="KEEP"):
    return {"backpressure": {"high": high, "slot": slot, "order": order}}


def test_backpressure_slot_used():
    # high 200, fwd 2. Tick 0: #1 and #2 enter P1's queue, P1 begins #1, #2 (200 bytes) stays queued. Tick 1: #3
    # finds 200 bytes in P1's queue: held, after the hit of 10.0.0.0/8 grew; it used its slot, so #4 is the last
    # packet of the step and #5 waits. Tick 2: P1's queue is empty (P1 sends #2), so #3 enters it; #5 goes to P2.
    spec = spec_of(buffer=1000, features=backpressure(slot="USED"))
    out = run(spec, SLOT_WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2",
        "0 ARRIVE #1 P3 10.0.0.1 100", "0 ARRIVE #2 P3 10.0.0.2 200", "0 ARRIVE #3 P3 10.0.0.3 100",
        "0 ARRIVE #4 P3 20.0.0.1 100", "0 ARRIVE #5 P3 20.0.0.2 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 HELD #3 P1", "1 FORWARD #4 P2", "1 SEND P1 #2", "1 SEND P2 #4",
        "2 SENT P2 #4", "2 FORWARD #3 P1", "2 FORWARD #5 P2", "2 SEND P2 #5",
        "3 SENT P1 #2", "3 SENT P2 #5", "3 SEND P1 #3",
        "4 SENT P1 #3",
        "END 6",
        "PACKET #1 SENT P3 P1 1 0 0", "PACKET #2 SENT P3 P1 3 1 0", "PACKET #3 SENT P3 P1 4 3 1",
        "PACKET #4 SENT P3 P2 2 1 0", "PACKET #5 SENT P3 P2 3 2 0",
        "PORT P1 0 3 400 0 4", "PORT P2 0 2 200 0 2", "PORT P3 5 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 4", "ROUTE 20.0.0.0/8 P2 2",
    ]


def test_backpressure_slot_free():
    # FREE: the held #3 gives its slot back, so the step of tick 1 also takes #5. The report is the same.
    spec = spec_of(buffer=1000, features=backpressure(slot="FREE"))
    out = run(spec, SLOT_WORKLOAD)
    assert out[10:19] == [
        "1 SENT P1 #1", "1 HELD #3 P1", "1 FORWARD #4 P2", "1 FORWARD #5 P2", "1 SEND P1 #2", "1 SEND P2 #4",
        "2 SENT P2 #4", "2 FORWARD #3 P1", "2 SEND P2 #5",
    ]
    assert out[24:29] == run(spec_of(buffer=1000, features=backpressure(slot="USED")), SLOT_WORKLOAD)[24:29]


ORDER_WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    ROUTE at=0 net=20.0.0.0/8 port=P2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
    END at=7
"""


def test_backpressure_order_last():
    # high 100, fwd 1, FIFO. P1 sends #1 from tick 0 to 3; #2 enters P1's queue at 1; #3 is held at 2. LAST: at
    # tick 3 the held #3 goes after #4, so #4 is taken (to P2); at tick 4 P1's queue is empty again and #3 enters it.
    spec = spec_of(fwd=1, features=backpressure(high=100, order="LAST"))
    out = run(spec, ORDER_WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2",
        "0 ARRIVE #1 P3 10.0.0.1 300", "0 ARRIVE #2 P3 10.0.0.2 100", "0 ARRIVE #3 P3 10.0.0.3 100",
        "0 ARRIVE #4 P3 20.0.0.1 100", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 FORWARD #2 P1",
        "2 HELD #3 P1",
        "3 SENT P1 #1", "3 FORWARD #4 P2", "3 SEND P1 #2", "3 SEND P2 #4",
        "4 SENT P1 #2", "4 SENT P2 #4", "4 FORWARD #3 P1", "4 SEND P1 #3",
        "5 SENT P1 #3",
        "END 7",
        "PACKET #1 SENT P3 P1 3 0 0", "PACKET #2 SENT P3 P1 4 3 0", "PACKET #3 SENT P3 P1 5 4 1",
        "PACKET #4 SENT P3 P2 4 3 0",
        "PORT P1 0 3 500 0 5", "PORT P2 0 1 100 0 1", "PORT P3 4 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 4", "ROUTE 20.0.0.0/8 P2 1",
    ]


def test_backpressure_order_keep():
    # KEEP: at tick 3 #3 comes first (number order) and finds #2 (100 bytes) in P1's queue: held again. #4 waits
    # until tick 5.
    out = run(spec_of(fwd=1, features=backpressure(high=100, order="KEEP")), ORDER_WORKLOAD)
    assert out[9:19] == ["2 HELD #3 P1", "3 SENT P1 #1", "3 HELD #3 P1", "3 SEND P1 #2",
                         "4 SENT P1 #2", "4 FORWARD #3 P1", "4 SEND P1 #3",
                         "5 SENT P1 #3", "5 FORWARD #4 P2", "5 SEND P2 #4"]
    assert "PACKET #3 SENT P3 P1 5 4 2" in out


def test_backpressure_round_counts_held():
    # ROUND, fwd 1, high 100. Tick 0 starts at P1 (#1), tick 1 at P2 (#2, into P1's queue), tick 2 at P3: #3 is held.
    # The held #3 is the packet taken last, so tick 3 starts at P1 (#4, to P2), not at P3. Then tick 4 starts at P2
    # (#5), and tick 5 at P3, whose #3 finally enters P1's queue.
    spec = spec_of(fwd=1, ingress="ROUND", features=backpressure(high=100))
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=20.0.0.2 size=100 prio=2
        END at=7
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2",
        "0 ARRIVE #1 P1 10.0.0.1 200", "0 ARRIVE #2 P2 10.0.0.2 100", "0 ARRIVE #3 P3 10.0.0.3 100",
        "0 ARRIVE #4 P1 20.0.0.1 100", "0 ARRIVE #5 P2 20.0.0.2 100", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 FORWARD #2 P1",
        "2 SENT P1 #1", "2 HELD #3 P1", "2 SEND P1 #2",
        "3 SENT P1 #2", "3 FORWARD #4 P2", "3 SEND P2 #4",
        "4 SENT P2 #4", "4 FORWARD #5 P2", "4 SEND P2 #5",
        "5 SENT P2 #5", "5 FORWARD #3 P1", "5 SEND P1 #3",
        "6 SENT P1 #3",
        "END 7",
        "PACKET #1 SENT P1 P1 2 0 0", "PACKET #2 SENT P2 P1 3 2 0", "PACKET #3 SENT P3 P1 6 5 1",
        "PACKET #4 SENT P1 P2 4 3 0", "PACKET #5 SENT P2 P2 5 4 0",
        "PORT P1 2 3 400 0 4", "PORT P2 2 2 200 0 2", "PORT P3 1 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 4", "ROUTE 20.0.0.0/8 P2 2",
    ]


def test_backpressure_ttl_again():
    # fwd 1, high 100. #3 (ttl 2) is taken at tick 2: its ttl goes down to 1, and it is held (#2 waits in P1's
    # queue). At tick 3 it is taken again: its ttl reaches 0 and it is dropped TTL, with no out port.
    spec = spec_of(fwd=1, features={"ttl": {"reply": "NONE", "rprio": 1}, **backpressure(high=100)})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2 ttl=2
        END at=6
    """)
    assert out[4:] == [
        "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 FORWARD #2 P1",
        "2 SENT P1 #1", "2 HELD #3 P1", "2 SEND P1 #2",
        "3 DROP #3 TTL",
        "4 SENT P1 #2",
        "END 6",
        "PACKET #1 SENT P2 P1 2 0 - 0", "PACKET #2 SENT P2 P1 4 2 - 0", "PACKET #3 DROPPED P2 - 3 3 0 1",
        "PORT P1 0 2 400 0 4", "PORT P2 3 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
        "TTL 1 0",
    ]


def test_backpressure_acl_police_again():
    # fwd 1, high 100, burst 400, fill 50. P2's bucket: 400 - 200 (#1) = 200; +50 - 100 (#2) = 150; +50 - 100 (#3,
    # held) = 100; +50 - 100 (#3 again) = 50; +50, +50 = 150 at the end. The PERMIT rule decides on #3 twice: 4
    # hits; the route has 4 hits too.
    spec = spec_of(fwd=1, features={"acl": {"field": "DST", "default": "PERMIT", "match": "FIRST"},
                                    "police": {"burst": 400, "fill": 50, "exceed": "DROP"},
                                    **backpressure(high=100)})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PERMIT at=0 net=10.0.0.0/8
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        END at=6
    """)
    assert out[5:] == [
        "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 FORWARD #2 P1",
        "2 SENT P1 #1", "2 HELD #3 P1", "2 SEND P1 #2",
        "3 SENT P1 #2", "3 FORWARD #3 P1", "3 SEND P1 #3",
        "4 SENT P1 #3",
        "END 6",
        "PACKET #1 SENT P2 P1 2 0 0", "PACKET #2 SENT P2 P1 3 2 0", "PACKET #3 SENT P2 P1 4 3 1",
        "PORT P1 0 3 400 0 4 400", "PORT P2 3 0 0 0 0 150", "PORT P3 0 0 0 0 0 400",
        "ROUTE 10.0.0.0/8 P1 4",
        "ACL PERMIT 10.0.0.0/8 4",
    ]


def test_backpressure_smoke_and_witnesses():
    smoke(["backpressure"])
    smoke(["backpressure", "rpf", "local", "acl", "police", "ttl", "linkdown", "aging"], n_specs=10, seed=1)
    found = witnessed_changes("backpressure")
    assert found.get("add", 0) >= 8, found
    assert found.get("A packet is", 0) >= 7, found  # high
    assert found.get("A held packet", 0) >= 7, found  # slot
    order = found.get("The packets that were held", 0) + found.get("The packets that were held are", 0)
    assert order >= 6, found
