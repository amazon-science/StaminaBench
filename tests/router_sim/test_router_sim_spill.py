"""Overflow ports (spill) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1 spill=P2
    ROUTE at=0 net=20.0.0.0/8 port=P2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=500 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=300 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.3 size=200 prio=2
    END at=6
"""


def spill_spec(push, drop="TAIL"):
    return spec_of(fwd=4, buffer=600, drop=drop, features={"spill": {"push": push}})


def test_spill_room_tail():
    # Buffer 600. #1 (500) enters P1, #2 (300) P2. #3 (200) does not fit the room 100 of P1; the room of P2 is 300:
    # it spills to P2. #4 (200): rooms 100 and 100, so under ROOM it does not spill, and TAIL drops it at P1.
    out = run(spill_spec("ROOM"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2",
        "0 ARRIVE #1 P3 10.0.0.1 500", "0 ARRIVE #2 P3 20.0.0.1 300", "0 ARRIVE #3 P3 10.0.0.2 200",
        "0 ARRIVE #4 P3 10.0.0.3 200",
        "0 FORWARD #1 P1", "0 FORWARD #2 P2", "0 SPILL #3 P2", "0 FORWARD #3 P2", "0 DROP #4 FULL",
        "0 SEND P1 #1", "0 SEND P2 #2",
        "3 SENT P2 #2", "3 SEND P2 #3",
        "5 SENT P1 #1", "5 SENT P2 #3",
        "END 6",
        "PACKET #1 SENT P3 P1 5 0", "PACKET #2 SENT P3 P2 3 0", "PACKET #3 SENT P3 P2 5 3",
        "PACKET #4 DROPPED P3 P1 0 0",
        "PORT P1 0 1 500 1 5 0", "PORT P2 0 2 500 0 5 1", "PORT P3 4 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3", "ROUTE 20.0.0.0/8 P2 1",
    ]


def test_spill_push():
    # PUSH: #4 spills to P2 even though it has no room there. Under TAIL it is dropped at P2, its out port. Under
    # HEAD the first packet of the queue of P2, #2 (300), is pushed out, and #4 enters it; P2 then sends #3 and #4.
    out = run(spill_spec("PUSH"), WORKLOAD)
    assert out[8:12] == ["0 SPILL #3 P2", "0 FORWARD #3 P2", "0 SPILL #4 P2", "0 DROP #4 FULL"]
    assert "PACKET #4 DROPPED P3 P2 0 0" in out
    assert out[-5:-2] == ["PORT P1 0 1 500 0 5 0", "PORT P2 0 2 500 1 5 2", "PORT P3 4 0 0 0 0 0"]
    out = run(spill_spec("PUSH", drop="HEAD"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2",
        "0 ARRIVE #1 P3 10.0.0.1 500", "0 ARRIVE #2 P3 20.0.0.1 300", "0 ARRIVE #3 P3 10.0.0.2 200",
        "0 ARRIVE #4 P3 10.0.0.3 200",
        "0 FORWARD #1 P1", "0 FORWARD #2 P2", "0 SPILL #3 P2", "0 FORWARD #3 P2", "0 SPILL #4 P2",
        "0 DROP #2 PUSHED", "0 FORWARD #4 P2", "0 SEND P1 #1", "0 SEND P2 #3",
        "2 SENT P2 #3", "2 SEND P2 #4",
        "4 SENT P2 #4",
        "5 SENT P1 #1",
        "END 6",
        "PACKET #1 SENT P3 P1 5 0", "PACKET #2 DROPPED P3 P2 0 0", "PACKET #3 SENT P3 P2 2 0",
        "PACKET #4 SENT P3 P2 4 2",
        "PORT P1 0 1 500 0 5 0", "PORT P2 0 2 400 1 4 2", "PORT P3 4 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3", "ROUTE 20.0.0.0/8 P2 1",
    ]


def test_spill_comes_before_the_drop_rule():
    # ROOM under HEAD: #3 spills to P2 although HEAD could push #1 out of P1, as the spill comes before the drop
    # rule. #4 fits neither room, does not spill, and HEAD pushes #1 out of P1 for it.
    out = run(spill_spec("ROOM", drop="HEAD"), WORKLOAD)
    assert out[8:13] == ["0 SPILL #3 P2", "0 FORWARD #3 P2", "0 DROP #1 PUSHED", "0 FORWARD #4 P1", "0 SEND P1 #4"]


def test_spill_after_ecmp():
    # HASH sums: #1 2 + 12 = 14, even: P1. #2 2 + 11 = 13, odd: P2. #3 3 + 13 = 16, even: P1, where the room is 100;
    # the room of its spill port P2 is 100 too, so under ROOM it does not spill and is dropped at P1. #4 3 + 14 = 17,
    # odd: P2, where the room is 100; P2 is its spill port, so it does not spill and is dropped at P2.
    spec = spec_of(fwd=4, buffer=600, features={"ecmp": {"pick": "HASH"}, "spill": {"push": "ROOM"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 alt=P2 spill=P2
        PACKET at=0 in=P1 src=1.0.0.1 dst=10.0.0.2 size=500 prio=2
        PACKET at=0 in=P1 src=1.0.0.1 dst=10.0.0.1 size=500 prio=2
        PACKET at=0 in=P1 src=1.0.0.2 dst=10.0.0.3 size=200 prio=2
        PACKET at=0 in=P1 src=1.0.0.2 dst=10.0.0.4 size=200 prio=2
        END at=1
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P1 10.0.0.2 500", "0 ARRIVE #2 P1 10.0.0.1 500", "0 ARRIVE #3 P1 10.0.0.3 200",
        "0 ARRIVE #4 P1 10.0.0.4 200",
        "0 FORWARD #1 P1", "0 FORWARD #2 P2", "0 DROP #3 FULL", "0 DROP #4 FULL", "0 SEND P1 #1", "0 SEND P2 #2",
        "END 1",
        "PACKET #1 SENDING P1 P1 - 0", "PACKET #2 SENDING P1 P2 - 0", "PACKET #3 DROPPED P1 P1 0 0",
        "PACKET #4 DROPPED P1 P2 0 0",
        "PORT P1 4 0 0 1 1 0", "PORT P2 0 0 0 1 1 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 4 P2 2",
    ]


SPILL_DOWN = """
    ROUTE at=0 net=10.0.0.0/8 port=P1 spill=P3
    DOWN at=0 port=P3
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=500 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
    UP at=2 port=P3
    END at=6
"""


def test_spill_linkdown():
    # #2 does not fit P1 (room 100). Under AVOID it never spills to P3, which is DOWN, and is dropped at P1. Under
    # KEEP it spills to P3 and waits there until the UP of tick 2.
    spec = spec_of(buffer=600, features={"linkdown": {"queue": "KEEP", "routes": "AVOID"}, "spill": {"push": "ROOM"}})
    assert run(spec, SPILL_DOWN) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 LINK_DOWN P3", "0 ARRIVE #1 P2 10.0.0.1 500", "0 ARRIVE #2 P2 10.0.0.2 200",
        "0 FORWARD #1 P1", "0 DROP #2 FULL", "0 SEND P1 #1",
        "2 LINK_UP P3",
        "5 SENT P1 #1",
        "END 6",
        "PACKET #1 SENT P2 P1 5 0", "PACKET #2 DROPPED P2 P1 0 0",
        "PORT P1 0 1 500 1 5 0 0", "PORT P2 2 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 2 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]
    spec = spec_of(buffer=600, features={"linkdown": {"queue": "KEEP", "routes": "KEEP"}, "spill": {"push": "ROOM"}})
    assert run(spec, SPILL_DOWN) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 LINK_DOWN P3", "0 ARRIVE #1 P2 10.0.0.1 500", "0 ARRIVE #2 P2 10.0.0.2 200",
        "0 FORWARD #1 P1", "0 SPILL #2 P3", "0 FORWARD #2 P3", "0 SEND P1 #1",
        "2 LINK_UP P3", "2 SEND P3 #2",
        "4 SENT P3 #2",
        "5 SENT P1 #1",
        "END 6",
        "PACKET #1 SENT P2 P1 5 0", "PACKET #2 SENT P2 P3 4 2",
        "PORT P1 0 1 500 0 5 0 0", "PORT P2 2 0 0 0 0 0 0", "PORT P3 0 1 200 0 2 2 1",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_spill_smoke_and_witnesses():
    smoke(["spill", "linkdown", "ecmp", "blackhole", "unroute"])
    found = witnessed_changes("spill")
    assert found.get("add", 0) >= 7, found
    assert found.get("A packet that does not fit its queue", 0) >= 6, found
