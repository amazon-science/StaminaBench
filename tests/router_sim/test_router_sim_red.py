"""Early drops on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=1
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.5 size=100 prio=2
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.6 size=100 prio=2
    END at=6
"""


def red(exempt, every=2, low=200):
    return spec_of(fwd=4, features={"red": {"min": low, "every": every, "exempt": exempt}})


def test_red_none():
    # min 200, every 2. At 0: #1 and #2 find 0 and 100 bytes (count 0); #3 finds 200 (count 1); #4 finds 300 (count
    # 2): dropped, count 0. P1 begins #1. At 1, P1 sent #1 and begins #2 after the forwarding step: #5 finds 200
    # (#2, #3: count 1), #6 finds 300 (count 2): dropped.
    out = run(red("NONE"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.2 100", "0 ARRIVE #3 P2 10.0.0.3 100",
        "0 ARRIVE #4 P2 10.0.0.4 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 DROP #4 EARLY", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 ARRIVE #5 P2 10.0.0.5 100", "1 ARRIVE #6 P2 10.0.0.6 100", "1 FORWARD #5 P1",
        "1 DROP #6 EARLY", "1 SEND P1 #2",
        "2 SENT P1 #2", "2 SEND P1 #3",
        "3 SENT P1 #3", "3 SEND P1 #5",
        "4 SENT P1 #5",
        "END 6",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 2 1", "PACKET #3 SENT P2 P1 3 2",
        "PACKET #4 DROPPED P2 P1 0 0", "PACKET #5 SENT P2 P1 4 2", "PACKET #6 DROPPED P2 P1 1 0",
        "PORT P1 0 4 400 2 4 2", "PORT P2 6 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 6",
    ]


def test_red_urgent():
    # URGENT: #4 (priority 1) is not counted and enters (count stays 1). At 1, #5 finds 300 bytes (#2, #3, #4): count
    # 2, dropped; #6 finds 300 again: count 1, it enters.
    out = run(red("URGENT"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.2 100", "0 ARRIVE #3 P2 10.0.0.3 100",
        "0 ARRIVE #4 P2 10.0.0.4 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 ARRIVE #5 P2 10.0.0.5 100", "1 ARRIVE #6 P2 10.0.0.6 100", "1 DROP #5 EARLY",
        "1 FORWARD #6 P1", "1 SEND P1 #2",
        "2 SENT P1 #2", "2 SEND P1 #3",
        "3 SENT P1 #3", "3 SEND P1 #4",
        "4 SENT P1 #4", "4 SEND P1 #6",
        "5 SENT P1 #6",
        "END 6",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 2 1", "PACKET #3 SENT P2 P1 3 2",
        "PACKET #4 SENT P2 P1 4 3", "PACKET #5 DROPPED P2 P1 1 0", "PACKET #6 SENT P2 P1 5 3",
        "PORT P1 0 5 500 1 5 1", "PORT P2 6 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 6",
    ]


def test_red_count_resets():
    # fwd 2. At 0, #1 and #2 find 0 and 100 bytes. P1 begins #1. At 1, #3 finds #2 (200): count 1; P1 begins #2 (2
    # ticks). At 2, #4 finds #3 (100 bytes): the count goes back to 0, so #5, which finds 200, makes it 1 and enters.
    spec = spec_of(fwd=2, features={"red": {"min": 200, "every": 2, "exempt": "NONE"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2
        PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.5 size=100 prio=2
        END at=8
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.2 200", "0 ARRIVE #3 P2 10.0.0.3 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 FORWARD #3 P1", "1 SEND P1 #2",
        "2 ARRIVE #4 P2 10.0.0.4 100", "2 ARRIVE #5 P2 10.0.0.5 100", "2 FORWARD #4 P1", "2 FORWARD #5 P1",
        "3 SENT P1 #2", "3 SEND P1 #3",
        "4 SENT P1 #3", "4 SEND P1 #4",
        "5 SENT P1 #4", "5 SEND P1 #5",
        "6 SENT P1 #5",
        "END 8",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 3 1", "PACKET #3 SENT P2 P1 4 3",
        "PACKET #4 SENT P2 P1 5 2", "PACKET #5 SENT P2 P1 6 3",
        "PORT P1 0 5 600 0 6 0", "PORT P2 5 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 5",
    ]


def test_red_after_classes():
    # Classes (cap of class 3 is 100, NEW) come first. #1 finds 0 bytes (count 0). #2 (prio 3, 200) is dropped for its
    # class and not counted, so #3 finds 200 bytes and makes the count 1 and enters, and #4 finds 300, makes it 2 and
    # is dropped early.
    spec = spec_of(fwd=4, features={"classes": {"cap2": 600, "cap3": 100, "over": "NEW"},
                                    "red": {"min": 200, "every": 2, "exempt": "NONE"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2
        END at=1
    """)
    assert out[5:] == [
        "0 FORWARD #1 P1", "0 DROP #2 CLASS", "0 FORWARD #3 P1", "0 DROP #4 EARLY", "0 SEND P1 #1",
        "END 1",
        "PACKET #1 SENDING P2 P1 - 0", "PACKET #2 DROPPED P2 P1 0 0", "PACKET #3 QUEUED P2 P1 - 1",
        "PACKET #4 DROPPED P2 P1 0 0",
        "PORT P1 0 0 0 2 1 1 1", "PORT P2 4 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 4",
    ]


def test_red_smoke_and_witnesses():
    smoke(["red"])
    smoke(["red", "classes", "ecn", "ttl", "linkdown", "aging", "boost"], n_specs=10, n_workloads=10)
    found = witnessed_changes("red")
    assert found.get("add", 0) >= 7, found
    assert found.get("Packets of priority 1 are", 0) >= 6, found
    assert found.get("A queue", 0) >= 5, found
    assert found.get("Every second counted packet is", 0) + found.get("Every third counted packet is", 0) >= 5, found
