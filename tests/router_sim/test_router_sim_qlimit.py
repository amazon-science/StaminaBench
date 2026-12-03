"""Packet limits on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.5 size=100 prio=2
    END at=4
"""
HEAD_LINES = [
    "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 300", "0 FORWARD #1 P1", "0 SEND P1 #1",
    "1 ARRIVE #2 P2 10.0.0.2 100", "1 ARRIVE #3 P2 10.0.0.3 100", "1 ARRIVE #4 P2 10.0.0.4 100",
    "1 ARRIVE #5 P2 10.0.0.5 100",
    "1 FORWARD #2 P1", "1 FORWARD #3 P1",
]


def limited(scope, drop="TAIL", features=None):
    return spec_of(fwd=4, drop=drop, features={"qlimit": {"max": 3, "scope": scope}, **(features or {})})


def test_qlimit_queue_tail():
    # Limit 3, only queued packets count. P1 sends #1 (300 bytes) from 0 to 3. At 1, #2, #3 and #4 enter; #5 has the
    # room 300 but the queue holds 3 packets: it does not fit, and TAIL drops it FULL. At 3 P1 sends #1 and begins #2.
    # The most packets of P1 is 3.
    out = run(limited("QUEUE"), WORKLOAD)
    assert out == HEAD_LINES + [
        "1 FORWARD #4 P1", "1 DROP #5 FULL",
        "3 SENT P1 #1", "3 SEND P1 #2",
        "END 4",
        "PACKET #1 SENT P2 P1 3 0", "PACKET #2 SENDING P2 P1 - 2", "PACKET #3 QUEUED P2 P1 - 3",
        "PACKET #4 QUEUED P2 P1 - 3", "PACKET #5 DROPPED P2 P1 1 0",
        "PORT P1 0 1 300 1 4 3", "PORT P2 5 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 5",
    ]


def test_qlimit_port_head():
    # PORT: #1, which P1 is sending, counts. #2 and #3 enter (2 queued, 3 held). #4 does not fit: HEAD drops #2, and
    # the queue holds 2 with #1, so #4 enters; #5 likewise drops #3. At 3 P1 begins #4, the first in queue order. The
    # queue never held more than 2 packets.
    out = run(limited("PORT", drop="HEAD"), WORKLOAD)
    assert out == HEAD_LINES + [
        "1 DROP #2 PUSHED", "1 FORWARD #4 P1", "1 DROP #3 PUSHED", "1 FORWARD #5 P1",
        "3 SENT P1 #1", "3 SEND P1 #4",
        "END 4",
        "PACKET #1 SENT P2 P1 3 0", "PACKET #2 DROPPED P2 P1 1 0", "PACKET #3 DROPPED P2 P1 1 0",
        "PACKET #4 SENDING P2 P1 - 2", "PACKET #5 QUEUED P2 P1 - 3",
        "PORT P1 0 1 300 2 4 2", "PORT P2 5 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 5",
    ]


def test_qlimit_preempt_goes_over():
    # P1 sends #1 (priority 3). At 1, #2 and #3 enter, then #4 (priority 1) is the third queued packet and stops #1,
    # which goes back into the queue: 4 packets, over the limit of 3. #5 does not fit (TAIL: FULL). P1 then begins #1
    # again, the first in queue order. The most packets of P1 is 4.
    spec = limited("QUEUE", features={"preempt": {"lower": "LOWEST", "resume": "RESTART"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=300 prio=3
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.5 size=100 prio=2
        END at=2
    """)
    assert out == HEAD_LINES + [
        "1 FORWARD #4 P1", "1 PREEMPT P1 #1", "1 DROP #5 FULL", "1 SEND P1 #1",
        "END 2",
        "PACKET #1 SENDING P2 P1 - 0", "PACKET #2 QUEUED P2 P1 - 1", "PACKET #3 QUEUED P2 P1 - 1",
        "PACKET #4 QUEUED P2 P1 - 1", "PACKET #5 DROPPED P2 P1 1 0",
        "PORT P1 0 0 0 1 2 1 4", "PORT P2 5 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 5",
    ]


def test_qlimit_does_not_spill():
    # The route spills to P3, but Overflow ports looks at the room only: #5 has room 300 at P1, so it does not spill,
    # and at P1 it does not fit by the limit (TAIL: FULL).
    spec = limited("QUEUE", features={"spill": {"push": "ROOM"}})
    out = run(spec, WORKLOAD.replace("port=P1", "port=P1 spill=P3").replace("END at=4", "END at=2"))
    assert out == HEAD_LINES + [
        "1 FORWARD #4 P1", "1 DROP #5 FULL",
        "END 2",
        "PACKET #1 SENDING P2 P1 - 0", "PACKET #2 QUEUED P2 P1 - 1", "PACKET #3 QUEUED P2 P1 - 1",
        "PACKET #4 QUEUED P2 P1 - 1", "PACKET #5 DROPPED P2 P1 1 0",
        "PORT P1 0 0 0 1 2 0 3", "PORT P2 5 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 5",
    ]


def test_qlimit_smoke_and_witnesses():
    smoke(["qlimit"])
    smoke(["qlimit", "largest", "newest", "hogdrop", "reserve", "preempt", "noise", "spill", "cutthrough", "fragment",
           "mirror", "sharedbuf"], n_specs=10, n_workloads=10)
    found = witnessed_changes("qlimit")
    assert found.get("add", 0) >= 7, found
    assert found.get("A queue may", 0) >= 7, found
    assert found.get("The packet that a port is sending", 0) + found.get("Only the queued packets of a queue", 0) >= 7
