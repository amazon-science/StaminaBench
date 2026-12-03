"""Class limits on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.5 size=300 prio=3
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.6 size=200 prio=2
    END at=7
"""


def test_classes_new():
    # Caps 300 (class 2) and 200 (class 3), fwd 4. At 0: #1 (200) and #2 (100) fill class 2 to 300; #3 would take it
    # to 400 and is dropped; #4 has priority 1 and no class. P1 begins #1 (2 ticks). At 1: #5 (300) is larger than the
    # cap of class 3; #6 (200) finds only #2 in class 2, as #1 is being sent: 100 + 200 = 300 fits.
    out = run(spec_of(fwd=4, features={"classes": {"cap2": 300, "cap3": 200, "over": "NEW"}}), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P2 10.0.0.1 200", "0 ARRIVE #2 P2 10.0.0.2 100", "0 ARRIVE #3 P2 10.0.0.3 100",
        "0 ARRIVE #4 P2 10.0.0.4 100", "0 ARRIVE #5 P2 10.0.0.5 300",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 DROP #3 CLASS", "0 FORWARD #4 P1", "0 SEND P1 #1",
        "1 ARRIVE #6 P2 10.0.0.6 200", "1 DROP #5 CLASS", "1 FORWARD #6 P1",
        "2 SENT P1 #1", "2 SEND P1 #2",
        "3 SENT P1 #2", "3 SEND P1 #4",
        "4 SENT P1 #4", "4 SEND P1 #6",
        "6 SENT P1 #6",
        "END 7",
        "PACKET #1 SENT P2 P1 2 0", "PACKET #2 SENT P2 P1 3 2", "PACKET #3 DROPPED P2 P1 0 0",
        "PACKET #4 SENT P2 P1 4 3", "PACKET #5 DROPPED P2 P1 1 1", "PACKET #6 SENT P2 P1 6 3",
        "PORT P1 0 4 600 2 6 2", "PORT P2 6 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 6",
    ]


def test_classes_old():
    # OLD: #3 drops the first queued packet of class 2, #1 (200), which leaves 100 + 100 = 200 in the class, and
    # enters; P1 then begins #2. #5 is still larger than the cap of class 3 and is dropped itself. At 1, class 2 holds
    # #3 (100): #6 fits.
    out = run(spec_of(fwd=4, features={"classes": {"cap2": 300, "cap3": 200, "over": "OLD"}}), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P2 10.0.0.1 200", "0 ARRIVE #2 P2 10.0.0.2 100", "0 ARRIVE #3 P2 10.0.0.3 100",
        "0 ARRIVE #4 P2 10.0.0.4 100", "0 ARRIVE #5 P2 10.0.0.5 300",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 DROP #1 CLASS", "0 FORWARD #3 P1", "0 FORWARD #4 P1",
        "0 SEND P1 #2",
        "1 SENT P1 #2", "1 ARRIVE #6 P2 10.0.0.6 200", "1 DROP #5 CLASS", "1 FORWARD #6 P1", "1 SEND P1 #3",
        "2 SENT P1 #3", "2 SEND P1 #4",
        "3 SENT P1 #4", "3 SEND P1 #6",
        "5 SENT P1 #6",
        "END 7",
        "PACKET #1 DROPPED P2 P1 0 0", "PACKET #2 SENT P2 P1 1 0", "PACKET #3 SENT P2 P1 2 1",
        "PACKET #4 SENT P2 P1 3 2", "PACKET #5 DROPPED P2 P1 1 1", "PACKET #6 SENT P2 P1 5 2",
        "PORT P1 0 4 500 2 5 2", "PORT P2 6 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 6",
    ]


def test_classes_old_then_full():
    # Buffer 300, cap of class 2 is 200, HEAD. #1 (prio 1, 100) and #2 (prio 2, 200) fill the queue; P1 is DOWN, so
    # nothing is sent. #3 (prio 2, 100): class 2 would hold 300, so #2 is dropped for the class; the queue then holds
    # 100 bytes and #3 fits. #4 (prio 3, 200, cap 300) passes its class; the room is 300 - 200 = 100, and HEAD pushes
    # #1 out (room 200).
    spec = spec_of(buffer=300, fwd=4, drop="HEAD",
                   features={"linkdown": {"queue": "KEEP", "routes": "KEEP"},
                             "classes": {"cap2": 200, "cap3": 300, "over": "OLD"}})
    out = run(spec, """
        DOWN at=0 port=P1
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.4 size=200 prio=3
        END at=1
    """)
    assert out == [
        "0 LINK_DOWN P1", "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.2 200", "0 ARRIVE #3 P2 10.0.0.3 100",
        "0 ARRIVE #4 P2 10.0.0.4 200",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 DROP #2 CLASS", "0 FORWARD #3 P1", "0 DROP #1 PUSHED",
        "0 FORWARD #4 P1",
        "END 1",
        "PACKET #1 DROPPED P2 P1 0 0", "PACKET #2 DROPPED P2 P1 0 0", "PACKET #3 QUEUED P2 P1 - 1",
        "PACKET #4 QUEUED P2 P1 - 1",
        "PORT P1 0 0 0 2 0 1 1", "PORT P2 4 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 4",
    ]


def test_classes_count_current_priorities():
    # Boost every 2 (queued packets only), cap of class 2 is 300. P1 is busy with #1 (prio 1, 300 bytes) until 3. #2
    # (prio 3, 200) is queued at 0 and moves up to priority 2 in the tally step of tick 1 (wait 2). At 2, #3 (prio 2,
    # 200) finds 200 bytes of class 2 in the queue: 400 is over the cap, and it is dropped. All three took the route.
    spec = spec_of(fwd=4, features={"classes": {"cap2": 300, "cap3": 300, "over": "NEW"},
                                    "boost": {"every": 2, "scope": "QUEUED", "reach": "ONE"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=300 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=3
        PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.3 size=200 prio=2
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 300", "0 ARRIVE #2 P2 10.0.0.2 200",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1",
        "1 BOOST #2 2",
        "2 ARRIVE #3 P2 10.0.0.3 200", "2 DROP #3 CLASS",
        "END 3",
        "PACKET #1 SENDING P2 P1 - 0 0", "PACKET #2 QUEUED P2 P1 - 3 1", "PACKET #3 DROPPED P2 P1 2 0 0",
        "PORT P1 0 0 0 1 3 1", "PORT P2 3 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_classes_smoke_and_witnesses():
    smoke(["classes"])
    smoke(["classes", "ttl", "linkdown", "aging", "boost"], n_specs=10, n_workloads=10)
    found = witnessed_changes("classes")
    assert found.get("add", 0) >= 7, found
    for key in ("A packet whose class would go over its cap is", "The cap of class 2 is", "The cap of class 3 is"):
        assert found.get(key, 0) >= 5, (key, found)
