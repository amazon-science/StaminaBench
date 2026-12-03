"""Flow pinning (pinning) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

LEAST = """
    ROUTE at=0 net=10.0.0.0/8 port=P1 alt=P2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
    PACKET at=0 in=P3 src=1.1.1.3 dst=10.0.0.1 size=300 prio=2
    PACKET at=1 in=P3 src=1.1.1.3 dst=10.0.0.1 size=100 prio=2
    PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    PACKET at=4 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    END at=6
"""


def least_spec(refresh):
    return spec_of(features={"ecmp": {"pick": "LEAST"}, "pinning": {"idle": 4, "refresh": refresh, "change": "KEEP"}})


def test_pinning_keeps_the_first_port():
    # ecmp LEAST. Tick 0: #1 goes to P1 (both queues empty, the route's port on a tie) and pins its flow to P1; #2 (a
    # second flow) goes to P2, as P1 holds 200 bytes, and pins its flow to P2. Tick 1: both queues are empty (their
    # packets are being sent), so LEAST would send #3 to P1 and then #4 to P2, but the pins send #3 to P2 and #4 to
    # P1, with no hits. USE: the pin of #4's flow has the last tick 1, so #5 at 4 uses it (4 < 1 + 4).
    out = run(least_spec("USE"), LEAST)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 200", "0 ARRIVE #2 P3 10.0.0.1 300",
        "0 FORWARD #1 P1", "0 FORWARD #2 P2", "0 SEND P1 #1", "0 SEND P2 #2",
        "1 ARRIVE #3 P3 10.0.0.1 100", "1 ARRIVE #4 P3 10.0.0.1 100", "1 PIN #3 P2", "1 FORWARD #3 P2",
        "1 PIN #4 P1", "1 FORWARD #4 P1",
        "2 SENT P1 #1", "2 SEND P1 #4",
        "3 SENT P1 #4", "3 SENT P2 #2", "3 SEND P2 #3",
        "4 SENT P2 #3", "4 ARRIVE #5 P3 10.0.0.1 100", "4 PIN #5 P1", "4 FORWARD #5 P1", "4 SEND P1 #5",
        "5 SENT P1 #5",
        "END 6",
        "PACKET #1 SENT P3 P1 2 0", "PACKET #2 SENT P3 P2 3 0", "PACKET #3 SENT P3 P2 4 2",
        "PACKET #4 SENT P3 P1 3 1", "PACKET #5 SENT P3 P1 5 0",
        "PORT P1 0 3 400 0 4", "PORT P2 0 2 400 0 4", "PORT P3 5 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2 P2 1",
        "PINNED 2 3",
    ]


def test_pinning_made():
    # MADE: the pin of #1's flow was made at 0, so at 4 (not less than 0 + 4) it is removed; #5 takes its route
    # (LEAST: both queues empty, P1) and pins the flow again.
    out = run(least_spec("MADE"), LEAST)
    assert out[18:24] == ["4 SENT P2 #3", "4 ARRIVE #5 P3 10.0.0.1 100", "4 FORWARD #5 P1", "4 SEND P1 #5",
                          "5 SENT P1 #5", "END 6"]
    assert out[-2:] == ["ROUTE 10.0.0.0/8 P1 3 P2 1", "PINNED 3 2"]


CHANGE = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    ROUTE at=0 net=20.0.0.0/8 port=P1
    ROUTE at=0 net=0.0.0.0/0 port=P3
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
    ROUTE at=1 net=10.0.0.0/8 port=P2
    PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    PACKET at=1 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
    DOWN at=2 port=P1
    PACKET at=2 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
    END at=4
"""


def change_spec(change):
    return spec_of(features={"linkdown": {"queue": "KEEP", "routes": "AVOID"},
                             "pinning": {"idle": 10, "refresh": "USE", "change": change}})


def test_pinning_match_and_down_port():
    # MATCH: the ROUTE_SET of 10.0.0.0/8 at 1 removes the pin of the flow to 10.0.0.1 only. #3 takes its route to P2
    # and pins that flow to P2; #4 uses the pin of the flow to 20.0.0.1 (P1). At 2 P1 is DOWN: under AVOID the pin of
    # #5's flow is removed, and #5 takes 0.0.0.0/0, as 20.0.0.0/8 goes to a DOWN port, and pins its flow to P3. #4
    # stays queued at the DOWN port.
    out = run(change_spec("MATCH"), CHANGE)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P1", "0 ROUTE_SET 0.0.0.0/0 P3",
        "0 ARRIVE #1 P3 10.0.0.1 100", "0 ARRIVE #2 P3 20.0.0.1 100", "0 FORWARD #1 P1", "0 FORWARD #2 P1",
        "0 SEND P1 #1",
        "1 SENT P1 #1", "1 ROUTE_SET 10.0.0.0/8 P2", "1 ARRIVE #3 P3 10.0.0.1 100", "1 ARRIVE #4 P3 20.0.0.1 100",
        "1 FORWARD #3 P2", "1 PIN #4 P1", "1 FORWARD #4 P1", "1 SEND P1 #2", "1 SEND P2 #3",
        "2 SENT P1 #2", "2 SENT P2 #3", "2 LINK_DOWN P1", "2 ARRIVE #5 P3 20.0.0.1 100", "2 FORWARD #5 P3",
        "2 SEND P3 #5",
        "3 SENT P3 #5",
        "END 4",
        "PACKET #1 SENT P3 P1 1 0", "PACKET #2 SENT P3 P1 2 1", "PACKET #3 SENT P3 P2 2 0",
        "PACKET #4 QUEUED P3 P1 - 3", "PACKET #5 SENT P3 P3 3 0",
        "PORT P1 0 2 200 0 2 2", "PORT P2 0 1 100 0 1 0", "PORT P3 5 1 100 0 1 0",
        "ROUTE 10.0.0.0/8 P2 2", "ROUTE 20.0.0.0/8 P1 1", "ROUTE 0.0.0.0/0 P3 1",
        "PINNED 4 1",
    ]


def test_pinning_all_and_keep():
    # ALL: the ROUTE_SET at 1 removes both pins, so #4 takes its route (a hit) and pins its flow again.
    out = run(change_spec("ALL"), CHANGE)
    assert out[12:15] == ["1 FORWARD #3 P2", "1 FORWARD #4 P1", "1 SEND P1 #2"]
    assert out[-4:] == ["ROUTE 10.0.0.0/8 P2 2", "ROUTE 20.0.0.0/8 P1 2", "ROUTE 0.0.0.0/0 P3 1", "PINNED 5 0"]
    # KEEP: #3 still goes to P1 by its pin, though its route now goes to P2; at 2 it waits behind the DOWN link.
    out = run(change_spec("KEEP"), CHANGE)
    assert out[12:17] == ["1 PIN #3 P1", "1 FORWARD #3 P1", "1 PIN #4 P1", "1 FORWARD #4 P1", "1 SEND P1 #2"]
    assert "PACKET #3 QUEUED P3 P1 - 3" in out and out[-4:] == [
        "ROUTE 10.0.0.0/8 P2 1", "ROUTE 20.0.0.0/8 P1 1", "ROUTE 0.0.0.0/0 P3 1", "PINNED 3 2"]


def test_pinning_after_policy_routes():
    # A policy route acts before the pins: #2, of the flow that #1 pinned to P1, goes to P3 by its source; the pin
    # is not used and stays.
    spec = spec_of(features={"pbr": {"pick": "FIRST", "down": "SKIP"},
                             "pinning": {"idle": 4, "refresh": "USE", "change": "KEEP"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=10.0.0.1 dst=9.9.9.9 size=100 prio=2
        POLICY at=1 src=10.0.0.0/8 port=P3
        PACKET at=1 in=P2 src=10.0.0.1 dst=9.9.9.9 size=100 prio=2
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 ARRIVE #1 P2 9.9.9.9 100", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 POLICY_SET 10.0.0.0/8 P3", "1 ARRIVE #2 P2 9.9.9.9 100", "1 POLICY #2 P3",
        "1 FORWARD #2 P3", "1 SEND P3 #2",
        "2 SENT P3 #2",
        "END 3",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P3 2 0",
        "PORT P1 0 1 100 0 1", "PORT P2 2 0 0 0 0", "PORT P3 0 1 100 0 1",
        "ROUTE 0.0.0.0/0 P1 1",
        "PBR 10.0.0.0/8 P3 1", "PINNED 1 0",
    ]


def test_pinning_smoke_and_witnesses():
    smoke(["pinning"])
    smoke(["pinning", "ecmp", "spill", "linkdown", "backpressure", "vlan", "arp", "sleep", "drain", "routecache",
           "multicast", "pbr", "recursive", "tunnel", "blackhole"], n_specs=10)
    found = witnessed_changes("pinning")
    print(found)
    assert found.get("add", 0) >= 7, found
