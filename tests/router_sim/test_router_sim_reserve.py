"""Reserved room on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=500 prio=1
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=1
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.3 size=200 prio=3
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.5 size=200 prio=1
    END at=2
"""
HEAD_LINES = [
    "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 500", "0 FORWARD #1 P1", "0 SEND P1 #1",
    "1 ARRIVE #2 P2 10.0.0.2 200", "1 ARRIVE #3 P2 10.0.0.3 200", "1 ARRIVE #4 P2 10.0.0.4 100",
    "1 ARRIVE #5 P2 10.0.0.5 200",
    "1 FORWARD #2 P1", "1 FORWARD #3 P1",
]


def reserved(who, mode, drop="TAIL", features=None):
    return spec_of(fwd=4, drop=drop, features={"reserve": {"reserved": 200, "who": who, "mode": mode},
                                               **(features or {})})


def test_reserve_fixed():
    # A reserve of 200 bytes for priority 1. P1 sends #1 (priority 1, so it has the whole room) until 5. At 1: #2 (priority 1) has the room 600; #3
    # (priority 3) has 400 - 200 = 200 and enters; #4 (priority 2) has 200 - 200 = 0 and is dropped FULL; #5
    # (priority 1) has the whole room 200 and enters.
    out = run(reserved("URGENT", "FIXED"), WORKLOAD)
    assert out == HEAD_LINES + [
        "1 DROP #4 FULL", "1 FORWARD #5 P1",
        "END 2",
        "PACKET #1 SENDING P2 P1 - 0", "PACKET #2 QUEUED P2 P1 - 1", "PACKET #3 QUEUED P2 P1 - 1",
        "PACKET #4 DROPPED P2 P1 1 0", "PACKET #5 QUEUED P2 P1 - 1",
        "PORT P1 0 0 0 1 2", "PORT P2 5 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 5",
    ]


def test_reserve_used():
    # USED: once #2 (priority 1, 200 bytes) is queued, the reserve is 200 - 200 = 0. #3 has the room 400 and #4 the
    # room 200: both enter. #5 (priority 1) then has the room 100 and is dropped FULL.
    out = run(reserved("URGENT", "USED"), WORKLOAD)
    assert out == HEAD_LINES + [
        "1 FORWARD #4 P1", "1 DROP #5 FULL",
        "END 2",
        "PACKET #1 SENDING P2 P1 - 0", "PACKET #2 QUEUED P2 P1 - 1", "PACKET #3 QUEUED P2 P1 - 1",
        "PACKET #4 QUEUED P2 P1 - 1", "PACKET #5 DROPPED P2 P1 1 0",
        "PORT P1 0 0 0 1 2", "PORT P2 5 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 5",
    ]


def test_reserve_high_head():
    # HIGH: the reserve is for priorities 1 and 2. #3 (priority 3) has 400 - 200 = 200 and enters; #4 (priority 2)
    # has the whole room 200 and enters. #5 (priority 1) has the room 100: HEAD drops #2 (room 300) and #5 enters. A
    # later priority-3 packet of 200 bytes at 2 has the room 100 - 200 = -100: HEAD drops #3 (room 100), then #4
    # (room 200), and it enters.
    out = run(reserved("HIGH", "FIXED", drop="HEAD"), WORKLOAD.replace(
        "END at=2", "PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.6 size=200 prio=3\nEND at=3"))
    assert out == HEAD_LINES + [
        "1 FORWARD #4 P1", "1 DROP #2 PUSHED", "1 FORWARD #5 P1",
        "2 ARRIVE #6 P2 10.0.0.6 200", "2 DROP #3 PUSHED", "2 DROP #4 PUSHED", "2 FORWARD #6 P1",
        "END 3",
        "PACKET #1 SENDING P2 P1 - 0", "PACKET #2 DROPPED P2 P1 1 0", "PACKET #3 DROPPED P2 P1 2 1",
        "PACKET #4 DROPPED P2 P1 2 1", "PACKET #5 QUEUED P2 P1 - 2", "PACKET #6 QUEUED P2 P1 - 1",
        "PORT P1 0 0 0 3 3", "PORT P2 6 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 6",
    ]


def test_reserve_with_shared_pool():
    # Pool 400, cap 300: the reserve is taken from the whole room. #2 (priority 2, 300) has 600 + 300 - 200 = 700;
    # #3 has 300 + 300 - 200 = 400; #4 has 0 + 300 - 200 = 100 and is dropped FULL; #5 (priority 1) has 300 and enters,
    # taking 300 pool bytes. The used pool bytes at the start of tally step 1 are 300.
    spec = reserved("URGENT", "FIXED", features={"sharedbuf": {"pool": 400, "cap": 300, "share": "ALL", "low": "POOL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=500 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=300 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.3 size=300 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.4 size=300 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.5 size=300 prio=1
        END at=2
    """)
    assert out[4:] == [
        "1 ARRIVE #2 P2 10.0.0.2 300", "1 ARRIVE #3 P2 10.0.0.3 300", "1 ARRIVE #4 P2 10.0.0.4 300",
        "1 ARRIVE #5 P2 10.0.0.5 300",
        "1 FORWARD #2 P1", "1 FORWARD #3 P1", "1 DROP #4 FULL", "1 FORWARD #5 P1",
        "END 2",
        "PACKET #1 SENDING P2 P1 - 0", "PACKET #2 QUEUED P2 P1 - 1", "PACKET #3 QUEUED P2 P1 - 1",
        "PACKET #4 DROPPED P2 P1 1 0", "PACKET #5 QUEUED P2 P1 - 1",
        "PORT P1 0 0 0 1 2", "PORT P2 5 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 5",
        "POOL 300 300",
    ]


def test_reserve_spills():
    # The route spills to P3 (ROOM). #2 (priority 2, 400) has 600 - 200 = 400 at P1 and enters. #3 (priority 2, 200)
    # has 200 - 200 = 0 at P1, so it may spill; at P3 it has 600 - 200 = 400, so it spills and enters there. P3 is
    # idle and begins to send it in the sending step.
    spec = reserved("URGENT", "FIXED", features={"spill": {"push": "ROOM"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 spill=P3
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=500 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=400 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.3 size=200 prio=2
        END at=2
    """)
    assert out[4:] == [
        "1 ARRIVE #2 P2 10.0.0.2 400", "1 ARRIVE #3 P2 10.0.0.3 200",
        "1 FORWARD #2 P1", "1 SPILL #3 P3", "1 FORWARD #3 P3", "1 SEND P3 #3",
        "END 2",
        "PACKET #1 SENDING P2 P1 - 0", "PACKET #2 QUEUED P2 P1 - 1", "PACKET #3 SENDING P2 P3 - 0",
        "PORT P1 0 0 0 0 2 0", "PORT P2 3 0 0 0 0 0", "PORT P3 0 0 0 0 1 1",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_reserve_smoke_and_witnesses():
    smoke(["reserve"])
    smoke(["reserve", "qlimit", "largest", "newest", "hogdrop", "sharedbuf", "classes", "spill", "boost", "remark",
           "police", "preempt"], n_specs=10, n_workloads=10)
    found = witnessed_changes("reserve")
    assert found.get("add", 0) >= 7, found
    assert found.get("The reserved room of a queue is", 0) >= 7, found
    assert found.get("The reserved room of a queue", 0) >= 5, found
    assert found.get("The reserve of a queue is", 0) + found.get("The queued packets that the reserved room is for",
                                                                  0) >= 7, found
