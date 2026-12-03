"""Largest packets first on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=500 prio=2
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.3 size=300 prio=2
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.5 size=200 prio=2
    PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.6 size=200 prio=2
    PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.7 size=300 prio=2
    PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.8 size=100 prio=2
    END at=3
"""
HEAD_LINES = [
    "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 500", "0 FORWARD #1 P1", "0 SEND P1 #1",
    "1 ARRIVE #2 P2 10.0.0.2 200", "1 ARRIVE #3 P2 10.0.0.3 300", "1 ARRIVE #4 P2 10.0.0.4 100",
    "1 ARRIVE #5 P2 10.0.0.5 200",
    "1 FORWARD #2 P1", "1 FORWARD #3 P1", "1 FORWARD #4 P1", "1 DROP #3 PUSHED", "1 FORWARD #5 P1",
    "2 ARRIVE #6 P2 10.0.0.6 200", "2 ARRIVE #7 P2 10.0.0.7 300", "2 ARRIVE #8 P2 10.0.0.8 100",
]


def largest(equal, **core):
    return spec_of(fwd=4, drop="LARGEST", features={"largest": {"equal": equal}}, **core)


def test_largest_strict():
    # P1 sends #1 (500 bytes) from tick 0 to 5, so its queue only fills. At 1: #2, #3 and #4 fill the 600 bytes; #5
    # (200) has room 0, and of the packets larger than 200 the largest is #3 (300): it is dropped, room 300. At 2 the
    # queue holds #2 200, #4 100, #5 200: room 100. #6 (200) and #7 (300) find no packet larger than themselves and
    # are dropped FULL (STRICT: #2 and #5, of the same size as #6, are never dropped for it). #8 (100) fits.
    out = run(largest("STRICT"), WORKLOAD)
    assert out == HEAD_LINES + [
        "2 DROP #6 FULL", "2 DROP #7 FULL", "2 FORWARD #8 P1",
        "END 3",
        "PACKET #1 SENDING P2 P1 - 0", "PACKET #2 QUEUED P2 P1 - 2", "PACKET #3 DROPPED P2 P1 1 0",
        "PACKET #4 QUEUED P2 P1 - 2", "PACKET #5 QUEUED P2 P1 - 2", "PACKET #6 DROPPED P2 P1 2 0",
        "PACKET #7 DROPPED P2 P1 2 0", "PACKET #8 QUEUED P2 P1 - 1",
        "PORT P1 0 0 0 3 3", "PORT P2 8 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 8",
    ]


def test_largest_also():
    # ALSO: at 1 #3 is still the largest. At 2, #6 (200) may drop #2 and #5, of its own size; of equal sizes the last
    # in queue order goes first, so #5 is dropped (room 300) and #6 enters. #7 (300) finds no packet of 300 bytes or
    # more and is dropped FULL; #8 fits the room of 100.
    out = run(largest("ALSO"), WORKLOAD)
    assert out == HEAD_LINES + [
        "2 DROP #5 PUSHED", "2 FORWARD #6 P1", "2 DROP #7 FULL", "2 FORWARD #8 P1",
        "END 3",
        "PACKET #1 SENDING P2 P1 - 0", "PACKET #2 QUEUED P2 P1 - 2", "PACKET #3 DROPPED P2 P1 1 0",
        "PACKET #4 QUEUED P2 P1 - 2", "PACKET #5 DROPPED P2 P1 2 1", "PACKET #6 QUEUED P2 P1 - 1",
        "PACKET #7 DROPPED P2 P1 2 0", "PACKET #8 QUEUED P2 P1 - 1",
        "PORT P1 0 0 0 3 3", "PORT P2 8 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 8",
    ]


def test_largest_several_with_reserve():
    # A reserve of 300 bytes for priority 1 (Reserved room): the queue holds #2 300, #3 200 and #4 100, all of
    # priority 1, so #5 (priority 2, 50 bytes) has the room 0 - 300 = -300. In LARGEST order #2 (room 0) is not
    # enough, #2 and #3 (room 200) are: both are dropped, the largest first, and #5 enters.
    spec = spec_of(fwd=4, drop="LARGEST", features={"largest": {"equal": "STRICT"},
                                                    "reserve": {"reserved": 300, "who": "URGENT", "mode": "FIXED"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=500 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=300 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.3 size=200 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.5 size=50 prio=2
        END at=2
    """)
    assert out[4:] == [
        "1 ARRIVE #2 P2 10.0.0.2 300", "1 ARRIVE #3 P2 10.0.0.3 200", "1 ARRIVE #4 P2 10.0.0.4 100",
        "1 ARRIVE #5 P2 10.0.0.5 50",
        "1 FORWARD #2 P1", "1 FORWARD #3 P1", "1 FORWARD #4 P1", "1 DROP #2 PUSHED", "1 DROP #3 PUSHED",
        "1 FORWARD #5 P1",
        "END 2",
        "PACKET #1 SENDING P2 P1 - 0", "PACKET #2 DROPPED P2 P1 1 0", "PACKET #3 DROPPED P2 P1 1 0",
        "PACKET #4 QUEUED P2 P1 - 1", "PACKET #5 QUEUED P2 P1 - 1",
        "PORT P1 0 0 0 2 2", "PORT P2 5 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 5",
    ]


def test_largest_smoke_and_witnesses():
    smoke(["largest"])
    smoke(["largest", "classes", "red", "sharedbuf", "tunnel", "fragment", "preempt", "boost", "ttl", "linkdown"],
          n_specs=10, n_workloads=10)
    found = witnessed_changes("largest")
    assert found.get("add", 0) >= 7, found
    assert sum(n for key, n in found.items() if key.startswith("Under `LARGEST`")) >= 7, found
