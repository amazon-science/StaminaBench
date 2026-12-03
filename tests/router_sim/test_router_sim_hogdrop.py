"""Queue hogs on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=500 prio=2
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=300 prio=2
    PACKET at=1 in=P1 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.4 size=200 prio=2
    PACKET at=1 in=P1 src=1.1.1.1 dst=10.0.0.5 size=200 prio=2
    PACKET at=2 in=P3 src=1.1.1.1 dst=10.0.0.6 size=300 prio=2
    PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.7 size=100 prio=2
    END at=3
"""
HEAD_LINES = [
    "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 500", "0 FORWARD #1 P1", "0 SEND P1 #1",
    "1 ARRIVE #2 P2 10.0.0.2 300", "1 ARRIVE #3 P1 10.0.0.3 100", "1 ARRIVE #4 P2 10.0.0.4 200",
    "1 ARRIVE #5 P1 10.0.0.5 200",
    "1 FORWARD #2 P1", "1 FORWARD #3 P1", "1 FORWARD #4 P1",
]
ARRIVALS_2 = ["2 ARRIVE #6 P3 10.0.0.6 300", "2 ARRIVE #7 P2 10.0.0.7 100"]


def hog(count, drop="HOG"):
    return spec_of(fwd=4, drop=drop, features={"hogdrop": {"count": count}})


def test_hogdrop_bytes():
    # P1 sends #1 until tick 5. At 1 the queue holds #2 (P2, 300), #3 (P1, 100), #4 (P2, 200): #5 (200) has room 0.
    # The load of P2 is 500, of P1 100: P2 is the hog, its last packet #4 is dropped (room 200). At 2 the queue holds
    # #2 (P2, 300), #3 (P1, 100), #5 (P1, 200): #6 (300) has room 0. P1 and P2 both have 300: P1 comes first in port
    # order, so #5 (room 200); then P2 has 300 and P1 100, so #2 (room 500), and #6 enters. #7 (100) has the room
    # 600 - 400 = 200. Pushed packets by in port: P1 #5, P2 #4 and #2.
    out = run(hog("BYTES"), WORKLOAD)
    assert out == HEAD_LINES + [
        "1 DROP #4 PUSHED", "1 FORWARD #5 P1",
    ] + ARRIVALS_2 + [
        "2 DROP #5 PUSHED", "2 DROP #2 PUSHED", "2 FORWARD #6 P1", "2 FORWARD #7 P1",
        "END 3",
        "PACKET #1 SENDING P3 P1 - 0", "PACKET #2 DROPPED P2 P1 2 1", "PACKET #3 QUEUED P1 P1 - 2",
        "PACKET #4 DROPPED P2 P1 1 0", "PACKET #5 DROPPED P1 P1 2 1", "PACKET #6 QUEUED P3 P1 - 1",
        "PACKET #7 QUEUED P2 P1 - 1",
        "PORT P1 2 0 0 3 3 1", "PORT P2 3 0 0 0 0 2", "PORT P3 2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 7",
    ]


def test_hogdrop_packets():
    # PACKETS: at 1, P2 has 2 packets and P1 1: #4 again. At 2, P1 has 2 (#3, #5) and P2 1: #5 (room 200); then P1
    # and P2 have 1 each, P1 first: #3 (room 300), and #6 enters. The queue holds #2 (P2) and #6 (P3), 600 bytes: #7
    # (100) has room 0; P2 and P3 have 1 packet each, P2 first: #2 is dropped and #7 enters.
    out = run(hog("PACKETS"), WORKLOAD)
    assert out == HEAD_LINES + [
        "1 DROP #4 PUSHED", "1 FORWARD #5 P1",
    ] + ARRIVALS_2 + [
        "2 DROP #5 PUSHED", "2 DROP #3 PUSHED", "2 FORWARD #6 P1", "2 DROP #2 PUSHED", "2 FORWARD #7 P1",
        "END 3",
        "PACKET #1 SENDING P3 P1 - 0", "PACKET #2 DROPPED P2 P1 2 1", "PACKET #3 DROPPED P1 P1 2 1",
        "PACKET #4 DROPPED P2 P1 1 0", "PACKET #5 DROPPED P1 P1 2 1", "PACKET #6 QUEUED P3 P1 - 1",
        "PACKET #7 QUEUED P2 P1 - 1",
        "PORT P1 2 0 0 4 3 2", "PORT P2 3 0 0 0 0 2", "PORT P3 2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 7",
    ]


def test_hogdrop_pushed_under_head():
    # The pushed packets count whatever the drop rule. HEAD: #5 drops #2 (room 300). At 2 the queue holds #3, #4, #5
    # (500 bytes): #6 (300) drops #3 (room 200), then #4 (room 400). #7 (100) has the room 100. Pushed: P1 #3, P2 #2
    # and #4.
    out = run(hog("BYTES", drop="HEAD"), WORKLOAD)
    assert out == HEAD_LINES + [
        "1 DROP #2 PUSHED", "1 FORWARD #5 P1",
    ] + ARRIVALS_2 + [
        "2 DROP #3 PUSHED", "2 DROP #4 PUSHED", "2 FORWARD #6 P1", "2 FORWARD #7 P1",
        "END 3",
        "PACKET #1 SENDING P3 P1 - 0", "PACKET #2 DROPPED P2 P1 1 0", "PACKET #3 DROPPED P1 P1 2 1",
        "PACKET #4 DROPPED P2 P1 2 1", "PACKET #5 QUEUED P1 P1 - 2", "PACKET #6 QUEUED P3 P1 - 1",
        "PACKET #7 QUEUED P2 P1 - 1",
        "PORT P1 2 0 0 3 3 1", "PORT P2 3 0 0 0 0 2", "PORT P3 2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 7",
    ]


def test_hogdrop_smoke_and_witnesses():
    smoke(["hogdrop"])
    smoke(["hogdrop", "mirror", "multicast", "fragment", "ttl", "local", "classes", "sharedbuf", "spill", "linkdown"],
          n_specs=10, n_workloads=10)
    found = witnessed_changes("hogdrop")
    assert found.get("add", 0) >= 7, found
    assert found.get("Under `HOG`, the load of an in port is", 0) >= 7, found
