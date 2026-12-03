"""Newest packets first on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=500 prio=3
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=1
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.3 size=200 prio=3
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.4 size=200 prio=2
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.5 size=200 prio=3
    PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.6 size=300 prio=3
    PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.7 size=100 prio=1
    END at=3
"""
HEAD_LINES = [
    "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 500", "0 FORWARD #1 P1", "0 SEND P1 #1",
    "1 ARRIVE #2 P2 10.0.0.2 200", "1 ARRIVE #3 P2 10.0.0.3 200", "1 ARRIVE #4 P2 10.0.0.4 200",
    "1 ARRIVE #5 P2 10.0.0.5 200",
    "1 FORWARD #2 P1", "1 FORWARD #3 P1", "1 FORWARD #4 P1",
]


def newest(prio):
    return spec_of(fwd=4, drop="NEWEST", features={"newest": {"prio": prio}})


def test_newest_any():
    # P1 sends #1 until tick 5. At 1, #2, #3 and #4 fill the queue; #5 (200) needs one packet dropped: the last in
    # queue order, #4. At 2 the queue holds #2, #3, #5 (600 bytes): #6 (300) drops #5 (room 200, not enough), then
    # #3 (room 400), and enters. #7 (100) has the room 600 - 500 = 100 and enters.
    out = run(newest("ANY"), WORKLOAD)
    assert out == HEAD_LINES + [
        "1 DROP #4 PUSHED", "1 FORWARD #5 P1",
        "2 ARRIVE #6 P2 10.0.0.6 300", "2 ARRIVE #7 P2 10.0.0.7 100",
        "2 DROP #5 PUSHED", "2 DROP #3 PUSHED", "2 FORWARD #6 P1", "2 FORWARD #7 P1",
        "END 3",
        "PACKET #1 SENDING P2 P1 - 0", "PACKET #2 QUEUED P2 P1 - 2", "PACKET #3 DROPPED P2 P1 2 1",
        "PACKET #4 DROPPED P2 P1 1 0", "PACKET #5 DROPPED P2 P1 2 1", "PACKET #6 QUEUED P2 P1 - 1",
        "PACKET #7 QUEUED P2 P1 - 1",
        "PORT P1 0 0 0 3 3", "PORT P2 7 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 7",
    ]


def test_newest_same():
    # SAME: #5 has priority 3, so only packets of priority 3 may be dropped for it: #4 (priority 2) is passed over and
    # #3 is dropped. At 2 the queue holds #2 (1), #4 (2), #5 (3): #6 (priority 3, 300 bytes) may drop only #5, which
    # gives room 200, so nothing is dropped and #6 is dropped FULL. #7 (priority 1) may drop any packet: the last, #5,
    # gives room 200, and #7 enters.
    out = run(newest("SAME"), WORKLOAD)
    assert out == HEAD_LINES + [
        "1 DROP #3 PUSHED", "1 FORWARD #5 P1",
        "2 ARRIVE #6 P2 10.0.0.6 300", "2 ARRIVE #7 P2 10.0.0.7 100",
        "2 DROP #6 FULL", "2 DROP #5 PUSHED", "2 FORWARD #7 P1",
        "END 3",
        "PACKET #1 SENDING P2 P1 - 0", "PACKET #2 QUEUED P2 P1 - 2", "PACKET #3 DROPPED P2 P1 1 0",
        "PACKET #4 QUEUED P2 P1 - 2", "PACKET #5 DROPPED P2 P1 2 1", "PACKET #6 DROPPED P2 P1 2 0",
        "PACKET #7 QUEUED P2 P1 - 1",
        "PORT P1 0 0 0 3 3", "PORT P2 7 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 7",
    ]


def test_newest_smoke_and_witnesses():
    smoke(["newest"])
    smoke(["newest", "classes", "red", "sharedbuf", "remark", "police", "boost", "preempt", "noise", "ttl"],
          n_specs=10, n_workloads=10)
    found = witnessed_changes("newest")
    assert found.get("add", 0) >= 7, found
    assert found.get("Under `NEWEST`, a packet may", 0) >= 7, found
