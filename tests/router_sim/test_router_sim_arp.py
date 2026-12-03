"""Neighbor resolution (arp) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P2
    PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=1 in=P1 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
    PACKET at=2 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=7 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=8 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    END at=12
"""
# Delay 2, limit 2. Tick 0: #1 parks and starts the resolution of 9.9.9.1 on P2 (ends at 2), #2 parks, #3 finds two
# parked packets: dropped, with P2 as its out port. Tick 1: #4 starts the resolution of 9.9.9.2 (ends at 3). Tick 2:
# 9.9.9.1 is resolved at the start of the forwarding step and #1, #2 enter the queue; #5 then finds it resolved.
# Tick 3: 9.9.9.2 is resolved, #4 enters. Parked packets do not wait: #1 and #4 have waits from their queued ticks
# only. #6 at 7 finds 9.9.9.1 resolved (7 - 2 < 6).
HEAD = [
    "0 ROUTE_SET 0.0.0.0/0 P2", "0 ARRIVE #1 P1 9.9.9.1 100", "0 ARRIVE #2 P1 9.9.9.1 100",
    "0 ARRIVE #3 P1 9.9.9.1 100", "0 PARK #1 P2", "0 RESOLVE P2 9.9.9.1", "0 PARK #2 P2", "0 DROP #3 UNRESOLVED",
    "1 ARRIVE #4 P1 9.9.9.2 100", "1 PARK #4 P2", "1 RESOLVE P2 9.9.9.2",
    "2 ARRIVE #5 P1 9.9.9.1 100", "2 RESOLVED P2 9.9.9.1", "2 FORWARD #1 P2", "2 FORWARD #2 P2", "2 FORWARD #5 P2",
    "2 SEND P2 #1",
    "3 SENT P2 #1", "3 RESOLVED P2 9.9.9.2", "3 FORWARD #4 P2", "3 SEND P2 #2",
    "4 SENT P2 #2", "4 SEND P2 #5",
    "5 SENT P2 #5", "5 SEND P2 #4",
    "6 SENT P2 #4",
    "7 ARRIVE #6 P1 9.9.9.1 100", "7 FORWARD #6 P2", "7 SEND P2 #6",
]


def resolution(refresh):
    return spec_of(ports=2, fwd=4, features={"arp": {"delay": 2, "life": 6, "limit": 2, "refresh": refresh}})


def test_use():
    # USE: #6 used 9.9.9.1 at 7, so #7 at 8 finds it resolved (8 - 7 < 6).
    out = run(resolution("USE"), WORKLOAD)
    assert out == HEAD + [
        "8 SENT P2 #6", "8 ARRIVE #7 P1 9.9.9.1 100", "8 FORWARD #7 P2", "8 SEND P2 #7",
        "9 SENT P2 #7",
        "END 12",
        "PACKET #1 SENT P1 P2 3 0", "PACKET #2 SENT P1 P2 4 1", "PACKET #3 DROPPED P1 P2 0 0",
        "PACKET #4 SENT P1 P2 6 2", "PACKET #5 SENT P1 P2 5 2", "PACKET #6 SENT P1 P2 8 0",
        "PACKET #7 SENT P1 P2 9 0",
        "PORT P1 7 0 0 0 0 0", "PORT P2 0 6 600 1 6 2",
        "ROUTE 0.0.0.0/0 P2 7",
    ]


def test_fixed():
    # FIXED: the resolution of 9.9.9.1 ended at 2, so it is not resolved from 8 on, whatever #6 did: #7 parks and
    # starts a new resolution, which ends at 10.
    out = run(resolution("FIXED"), WORKLOAD)
    assert out == HEAD + [
        "8 SENT P2 #6", "8 ARRIVE #7 P1 9.9.9.1 100", "8 PARK #7 P2", "8 RESOLVE P2 9.9.9.1",
        "10 RESOLVED P2 9.9.9.1", "10 FORWARD #7 P2", "10 SEND P2 #7",
        "11 SENT P2 #7",
        "END 12",
        "PACKET #1 SENT P1 P2 3 0", "PACKET #2 SENT P1 P2 4 1", "PACKET #3 DROPPED P1 P2 0 0",
        "PACKET #4 SENT P1 P2 6 2", "PACKET #5 SENT P1 P2 5 2", "PACKET #6 SENT P1 P2 8 0",
        "PACKET #7 SENT P1 P2 11 0",
        "PORT P1 7 0 0 0 0 0", "PORT P2 0 6 600 1 6 3",
        "ROUTE 0.0.0.0/0 P2 7",
    ]


def test_down_fails_and_no_aging():
    # Ingress PRIORITY parks #2 (prio 1) before #1; the resolution of 9.9.9.1 ends at 3 while P2 is DOWN: it fails,
    # and #1, #2 are dropped in the order of their numbers. That of 9.9.9.2 (from 1) ends at 4, after the UP command:
    # #3 enters the queue. Parked packets do not wait, so aging (limit 2) never drops them.
    spec = spec_of(ports=2, fwd=4, ingress="PRIORITY", features={
        "arp": {"delay": 3, "life": 6, "limit": 3, "refresh": "USE"},
        "linkdown": {"queue": "KEEP", "routes": "KEEP"},
        "aging": {"limit": 2, "scope": "ALL"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P2
        PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=3
        PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=1
        PACKET at=1 in=P1 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
        DOWN at=2 port=P2
        UP at=4 port=P2
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P2", "0 ARRIVE #1 P1 9.9.9.1 100", "0 ARRIVE #2 P1 9.9.9.1 100", "0 PARK #2 P2",
        "0 RESOLVE P2 9.9.9.1", "0 PARK #1 P2",
        "1 ARRIVE #3 P1 9.9.9.2 100", "1 PARK #3 P2", "1 RESOLVE P2 9.9.9.2",
        "2 LINK_DOWN P2",
        "3 RESOLVE_FAILED P2 9.9.9.1", "3 DROP #1 UNRESOLVED", "3 DROP #2 UNRESOLVED",
        "4 LINK_UP P2", "4 RESOLVED P2 9.9.9.2", "4 FORWARD #3 P2", "4 SEND P2 #3",
        "5 SENT P2 #3",
        "END 6",
        "PACKET #1 DROPPED P1 P2 3 0", "PACKET #2 DROPPED P1 P2 3 0", "PACKET #3 SENT P1 P2 5 0",
        "PORT P1 3 0 0 0 0 0 0 0", "PORT P2 0 1 100 2 1 2 0 2",
        "ROUTE 0.0.0.0/0 P2 3",
    ]


def test_full_vlan_send_first():
    # Sending comes first. #1 to #3 (300 bytes) park; #4 (VLAN 2) is dropped for its VLAN before it could park. At 1
    # the resolution ends (delay 1) at the start of the forwarding step: #1 and #2 fill the 600 bytes of the queue
    # and #3 is dropped FULL. The sending step of 1 came before, so P2 begins #1 at 2 (3 ticks).
    spec = spec_of(ports=2, fwd=4, send_first=True, features={
        "vlan": {"start": "ONE", "miss": "DROP"},
        "arp": {"delay": 1, "life": 6, "limit": 3, "refresh": "FIXED"}})
    out = run(spec, """
        JOINVLAN at=0 port=P1 vlan=2
        ROUTE at=0 net=0.0.0.0/0 port=P2
        PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=300 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=300 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=300 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2 vlan=2
        END at=6
    """)
    assert out == [
        "0 VLAN_JOIN P1 2", "0 ROUTE_SET 0.0.0.0/0 P2", "0 ARRIVE #1 P1 9.9.9.1 300", "0 ARRIVE #2 P1 9.9.9.1 300",
        "0 ARRIVE #3 P1 9.9.9.1 300", "0 ARRIVE #4 P1 9.9.9.1 100", "0 PARK #1 P2", "0 RESOLVE P2 9.9.9.1",
        "0 PARK #2 P2", "0 PARK #3 P2", "0 DROP #4 VLAN",
        "1 RESOLVED P2 9.9.9.1", "1 FORWARD #1 P2", "1 FORWARD #2 P2", "1 DROP #3 FULL",
        "2 SEND P2 #1",
        "5 SENT P2 #1", "5 SEND P2 #2",
        "END 6",
        "PACKET #1 SENT P1 P2 5 1", "PACKET #2 SENDING P1 P2 - 4", "PACKET #3 DROPPED P1 P2 1 0",
        "PACKET #4 DROPPED P1 P2 0 0",
        "PORT P1 4 0 0 0 0 1,2 0", "PORT P2 0 1 300 2 4 1 1",
        "ROUTE 0.0.0.0/0 P2 4",
    ]


def test_arp_smoke_and_witnesses():
    smoke(["arp", "vlan", "ingresscap", "ttl", "linkdown", "aging"])
    found = witnessed_changes("arp")
    assert found.get("add", 0) >= 7, found
    for key in ("A resolved address", "A resolution", "The life of a resolved address is"):
        assert found.get(key, 0) >= 6, (key, found)
    assert sum(n for key, n in found.items() if key.startswith("Up to")) >= 6, found
