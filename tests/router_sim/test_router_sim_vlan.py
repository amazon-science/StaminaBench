"""VLANs (vlan) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# P1 and P3 join VLAN 2; the second JOINVLAN fails (P1 is a member), and so does the LEAVEVLAN for P4 (3 ports). The
# route 10.1.0.0/16 goes to P2, which is in VLAN 1 only, and 10.0.0.0/8 to P3. At 1, P3 leaves VLAN 2.
WORKLOAD = """
    JOINVLAN at=0 port=P1 vlan=2
    JOINVLAN at=0 port=P3 vlan=2
    JOINVLAN at=0 port=P1 vlan=2
    LEAVEVLAN at=0 port=P4 vlan=1
    ROUTE at=0 net=10.0.0.0/8 port=P3
    ROUTE at=0 net=10.1.0.0/16 port=P2
    PACKET at=0 in=P1 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2 vlan=2
    PACKET at=0 in=P1 src=1.1.1.1 dst=10.1.0.2 size=100 prio=2
    PACKET at=0 in=P1 src=1.1.1.1 dst=10.1.0.3 size=100 prio=2 vlan=3
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.1.0.4 size=100 prio=2 vlan=2
    LEAVEVLAN at=1 port=P3 vlan=2
    PACKET at=1 in=P1 src=1.1.1.1 dst=10.1.0.5 size=100 prio=2 vlan=2
    END at=4
"""
COMMANDS = ["0 VLAN_JOIN P1 2", "0 VLAN_JOIN P3 2", "0 VLAN_FAILED P1 2", "0 VLAN_FAILED P4 1",
            "0 ROUTE_SET 10.0.0.0/8 P3", "0 ROUTE_SET 10.1.0.0/16 P2"]
# #3 (VLAN 3) arrives on P1 and #4 (VLAN 2) on P2, which are not members of those VLANs: dropped on arrival.
ARRIVALS = ["0 ARRIVE #1 P1 10.1.0.1 100", "0 ARRIVE #2 P1 10.1.0.2 100", "0 ARRIVE #3 P1 10.1.0.3 100",
            "0 DROP #3 VLAN", "0 ARRIVE #4 P2 10.1.0.4 100", "0 DROP #4 VLAN"]


def vlans(miss):
    return spec_of(fwd=4, features={"vlan": {"start": "ONE", "miss": miss}})


def test_next():
    # NEXT: #1 (VLAN 2) may not take 10.1.0.0/16 (P2) and takes 10.0.0.0/8 (P3). #2 (VLAN 1) takes the longest,
    # 10.1.0.0/16. At 1 neither port of the routes is in VLAN 2: #5 has no route.
    out = run(vlans("NEXT"), WORKLOAD)
    assert out == COMMANDS + ARRIVALS + [
        "0 FORWARD #1 P3", "0 FORWARD #2 P2", "0 SEND P2 #2", "0 SEND P3 #1",
        "1 SENT P2 #2", "1 SENT P3 #1", "1 VLAN_LEAVE P3 2", "1 ARRIVE #5 P1 10.1.0.5 100", "1 DROP #5 NOROUTE",
        "END 4",
        "PACKET #1 SENT P1 P3 1 0", "PACKET #2 SENT P1 P2 1 0", "PACKET #3 DROPPED P1 - 0 0",
        "PACKET #4 DROPPED P2 - 0 0", "PACKET #5 DROPPED P1 - 1 0",
        "PORT P1 4 0 0 0 0 1,2", "PORT P2 1 1 100 0 1 1", "PORT P3 0 1 100 0 1 1",
        "ROUTE 10.0.0.0/8 P3 1", "ROUTE 10.1.0.0/16 P2 1",
    ]


def test_drop():
    # DROP: #1 and #5 take 10.1.0.0/16 as usual (its hits grow), and their out port P2 is not in VLAN 2: dropped,
    # with P2 as their out port.
    out = run(vlans("DROP"), WORKLOAD)
    assert out == COMMANDS + ARRIVALS + [
        "0 DROP #1 VLAN", "0 FORWARD #2 P2", "0 SEND P2 #2",
        "1 SENT P2 #2", "1 VLAN_LEAVE P3 2", "1 ARRIVE #5 P1 10.1.0.5 100", "1 DROP #5 VLAN",
        "END 4",
        "PACKET #1 DROPPED P1 P2 0 0", "PACKET #2 SENT P1 P2 1 0", "PACKET #3 DROPPED P1 - 0 0",
        "PACKET #4 DROPPED P2 - 0 0", "PACKET #5 DROPPED P1 P2 1 0",
        "PORT P1 4 0 0 0 0 1,2", "PORT P2 1 1 100 2 1 1", "PORT P3 0 0 0 0 0 1",
        "ROUTE 10.0.0.0/8 P3 0", "ROUTE 10.1.0.0/16 P2 3",
    ]


def test_all_reply_and_down():
    # ALL: P2 leaves the three VLANs (the fourth LEAVEVLAN fails) and its field is `-`. #1 (VLAN 3, ttl 1) is
    # dropped at 0; its reply #2 is in VLAN 1 and may not take 10.0.0.0/8 (P2), so it takes 0.0.0.0/0 (P1). At 2,
    # #3 arrives on the DOWN port P2: dropped DOWN before the VLAN check.
    spec = spec_of(ports=2, features={"ttl": {"reply": "SEND", "rprio": 1}, "vlan": {"start": "ALL", "miss": "NEXT"},
                                      "linkdown": {"queue": "KEEP", "routes": "AVOID"}})
    out = run(spec, """
        LEAVEVLAN at=0 port=P2 vlan=1
        LEAVEVLAN at=0 port=P2 vlan=2
        LEAVEVLAN at=0 port=P2 vlan=3
        LEAVEVLAN at=0 port=P2 vlan=3
        ROUTE at=0 net=0.0.0.0/0 port=P1
        ROUTE at=0 net=10.0.0.0/8 port=P2
        PACKET at=0 in=P1 src=10.0.0.9 dst=20.0.0.1 size=100 prio=2 ttl=1 vlan=3
        DOWN at=2 port=P2
        PACKET at=2 in=P2 src=10.0.0.8 dst=20.0.0.2 size=100 prio=2
        END at=4
    """)
    assert out == [
        "0 VLAN_LEAVE P2 1", "0 VLAN_LEAVE P2 2", "0 VLAN_LEAVE P2 3", "0 VLAN_FAILED P2 3",
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 ROUTE_SET 10.0.0.0/8 P2", "0 ARRIVE #1 P1 20.0.0.1 100", "0 DROP #1 TTL",
        "0 REPLY #2 #1",
        "1 FORWARD #2 P1", "1 SEND P1 #2",
        "2 SENT P1 #2", "2 LINK_DOWN P2", "2 ARRIVE #3 P2 20.0.0.2 100", "2 DROP #3 DOWN",
        "END 4",
        "PACKET #1 DROPPED P1 - 0 0 0", "PACKET #2 SENT P1 P1 2 1 -", "PACKET #3 DROPPED P2 - 2 0 -",
        "PORT P1 1 1 64 0 1 1,2,3 0", "PORT P2 1 0 0 0 0 - 2",
        "ROUTE 0.0.0.0/0 P1 1", "ROUTE 10.0.0.0/8 P2 0",
        "TTL 1 1",
    ]


def test_vlan_smoke_and_witnesses():
    smoke(["vlan", "ingresscap", "ratelimit", "remark", "ttl", "linkdown"])
    found = witnessed_changes("vlan")
    assert found.get("add", 0) >= 7, found
    assert found.get("Every port is", 0) >= 6, found
    assert sum(n for key, n in found.items() if key.startswith("A packet whose best route")) >= 6, found
