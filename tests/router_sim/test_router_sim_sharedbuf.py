"""Shared buffer on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    ROUTE at=0 net=20.0.0.0/8 port=P2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=300 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.3 size=300 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2
    PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.5 size=200 prio=2
    PACKET at=1 in=P3 src=1.1.1.1 dst=20.0.0.1 size=600 prio=2
    PACKET at=1 in=P3 src=1.1.1.1 dst=20.0.0.2 size=300 prio=2
    PACKET at=1 in=P3 src=1.1.1.1 dst=20.0.0.3 size=200 prio=2
    END at=3
"""
ARRIVALS_0 = ["0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2", "0 ARRIVE #1 P3 10.0.0.1 300",
              "0 ARRIVE #2 P3 10.0.0.2 300", "0 ARRIVE #3 P3 10.0.0.3 300", "0 ARRIVE #4 P3 10.0.0.4 100"]
ARRIVALS_1 = ["1 ARRIVE #5 P3 10.0.0.5 200", "1 ARRIVE #6 P3 20.0.0.1 600", "1 ARRIVE #7 P3 20.0.0.2 300",
              "1 ARRIVE #8 P3 20.0.0.3 200"]


def shared(drop="TAIL", share="ALL", low="POOL"):
    return spec_of(buffer=600, fwd=4, drop=drop, send_first=True,
                   features={"sharedbuf": {"pool": 400, "cap": 300, "share": share, "low": low}})


def test_sharedbuf_tail():
    # Buffer 600, pool 400, cap 300; sending comes first. At 0: #1 and #2 fill the own room of P1; #3 has the share
    # min(400, 300 - 0) = 300 and enters (300 pool bytes); #4 has min(100, 300 - 300) = 0 and is dropped FULL. Tally
    # 0: used 300. At 1, P1 begins #1 (3 ticks), its queue is 600 (no pool bytes). #5: min(400, 300) = 300, enters (200
    # pool bytes). #6 fills the own room of P2. #7: min(free 200, 300) = 200 < 300, dropped; #8 fits 200 (used 400).
    # At 2, P2 begins #6: its pool bytes are 0, and used is 200 at the end; the peak was 400 (tally 1).
    out = run(shared(), WORKLOAD)
    assert out == ARRIVALS_0 + [
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 DROP #4 FULL",
    ] + ARRIVALS_1 + [
        "1 SEND P1 #1", "1 FORWARD #5 P1", "1 FORWARD #6 P2", "1 DROP #7 FULL", "1 FORWARD #8 P2",
        "2 SEND P2 #6",
        "END 3",
        "PACKET #1 SENDING P3 P1 - 1", "PACKET #2 QUEUED P3 P1 - 3", "PACKET #3 QUEUED P3 P1 - 3",
        "PACKET #4 DROPPED P3 P1 0 0", "PACKET #5 QUEUED P3 P1 - 2", "PACKET #6 SENDING P3 P2 - 1",
        "PACKET #7 DROPPED P3 P2 1 0", "PACKET #8 QUEUED P3 P2 - 2",
        "PORT P1 0 0 0 1 2", "PORT P2 0 0 0 1 1", "PORT P3 8 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 5", "ROUTE 20.0.0.0/8 P2 3",
        "POOL 200 400",
    ]


def test_sharedbuf_head():
    # HEAD: #4 finds room 0 and pushes #1 out (room 300); P1 then holds 700 (100 pool bytes). At 1, P1 begins #2; its
    # queue is 400. #5 enters its own room. #7 has the share min(400, 300) = 300 and enters (P2 holds 900, used 300);
    # #8 finds min(100, 0) = 0, and HEAD pushes #6 out (room 600). Used is 0 from then on.
    out = run(shared(drop="HEAD"), WORKLOAD)
    assert out == ARRIVALS_0 + [
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 DROP #1 PUSHED", "0 FORWARD #4 P1",
    ] + ARRIVALS_1 + [
        "1 SEND P1 #2", "1 FORWARD #5 P1", "1 FORWARD #6 P2", "1 FORWARD #7 P2", "1 DROP #6 PUSHED",
        "1 FORWARD #8 P2",
        "2 SEND P2 #7",
        "END 3",
        "PACKET #1 DROPPED P3 P1 0 0", "PACKET #2 SENDING P3 P1 - 1", "PACKET #3 QUEUED P3 P1 - 3",
        "PACKET #4 QUEUED P3 P1 - 3", "PACKET #5 QUEUED P3 P1 - 2", "PACKET #6 DROPPED P3 P2 1 0",
        "PACKET #7 SENDING P3 P2 - 1", "PACKET #8 QUEUED P3 P2 - 2",
        "PORT P1 0 0 0 1 2", "PORT P2 0 0 0 1 1", "PORT P3 8 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 5", "ROUTE 20.0.0.0/8 P2 3",
        "POOL 0 100",
    ]


def test_sharedbuf_half_own():
    # HALF and OWN. #1 and #2 fill the own room. #3 (200) has the share min(400 / 2, 300) = 200 and enters (200 pool
    # bytes). #4 has priority 3: only the own room, 0, and it is dropped FULL. Tally 0: used 200. At 1, P1 begins #1
    # (queue 500): #5 has the own room 100 plus min(400 / 2, 300) = 200, and enters (100 pool bytes).
    spec = shared(share="HALF", low="OWN")
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=300 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.3 size=200 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.4 size=100 prio=3
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.5 size=200 prio=2
        END at=2
    """)
    assert out[5:] == [
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 DROP #4 FULL",
        "1 ARRIVE #5 P3 10.0.0.5 200", "1 SEND P1 #1", "1 FORWARD #5 P1",
        "END 2",
        "PACKET #1 SENDING P3 P1 - 1", "PACKET #2 QUEUED P3 P1 - 2", "PACKET #3 QUEUED P3 P1 - 2",
        "PACKET #4 DROPPED P3 P1 0 0", "PACKET #5 QUEUED P3 P1 - 1",
        "PORT P1 0 0 0 1 1", "PORT P2 0 0 0 0 0", "PORT P3 5 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 5",
        "POOL 100 200",
    ]


def test_sharedbuf_smoke_and_witnesses():
    smoke(["sharedbuf"])
    smoke(["sharedbuf", "classes", "red", "ecn", "boost", "ttl", "linkdown", "aging"], n_specs=10, n_workloads=10)
    found = witnessed_changes("sharedbuf")
    assert found.get("add", 0) >= 7, found
    for key in ("A queue may", "Packets of priority 3 may", "The shared pool"):
        assert found.get(key, 0) >= 5, (key, found)
