"""Drop statistics on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# 3 ports, buffer 300, fwd 2, TAIL. Tick 0: #1 has no route (NOROUTE); #2 enters P1, which sends it until 2. Tick 1:
# #5 arrives on P4, which the router lacks, and is dropped in the commands step (NOPORT); in the forwarding step #3
# enters P1 (room 300), and #4 (150 bytes) finds room 100 and is dropped (FULL). Tick 2: #6 has no route.
WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=11.0.0.1 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
    PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
    PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.3 size=150 prio=2
    PACKET at=1 in=P4 src=1.1.1.1 dst=10.0.0.4 size=64 prio=2
    PACKET at=2 in=P2 src=1.1.1.1 dst=12.0.0.1 size=50 prio=2
    END at=6
"""
EVENTS = [
    "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 11.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.1 200", "0 DROP #1 NOROUTE",
    "0 FORWARD #2 P1", "0 SEND P1 #2",
    "1 ARRIVE #3 P3 10.0.0.2 200", "1 ARRIVE #4 P3 10.0.0.3 150", "1 ARRIVE #5 P4 10.0.0.4 64", "1 DROP #5 NOPORT",
    "1 FORWARD #3 P1", "1 DROP #4 FULL",
    "2 SENT P1 #2", "2 ARRIVE #6 P2 12.0.0.1 50", "2 DROP #6 NOROUTE", "2 SEND P1 #3",
    "4 SENT P1 #3",
    "END 6",
    "PACKET #1 DROPPED P2 - 0 0", "PACKET #2 SENT P2 P1 2 0", "PACKET #3 SENT P3 P1 4 1",
    "PACKET #4 DROPPED P3 P1 1 0", "PACKET #5 DROPPED P4 - 1 0", "PACKET #6 DROPPED P2 - 2 0",
]
# NOROUTE: #1 and #6, 150 bytes; NOPORT: #5, 64 bytes; FULL: #4, 150 bytes. First DROP events: NOROUTE at 0, NOPORT
# and then FULL at 1.
NOROUTE, NOPORT, FULL = "DROPS NOROUTE 2 150", "DROPS NOPORT 1 64", "DROPS FULL 1 150"


def drops(order, unit):
    return run(spec_of(buffer=300, features={"dropstats": {"order": order, "unit": unit}}), WORKLOAD)


def ports(p2, p3):
    # In drops: P2 has #1 and #6, P3 has #4; #5 arrived on P4, which the router lacks, and counts for no port.
    return ["PORT P1 0 2 400 1 4 0", f"PORT P2 3 0 0 0 0 {p2}", f"PORT P3 2 0 0 0 0 {p3}", "ROUTE 10.0.0.0/8 P1 3"]


def test_orders_packets():
    assert drops("NAME", "PACKETS") == EVENTS + ports(2, 1) + [FULL, NOPORT, NOROUTE]
    # COUNT: NOROUTE has 2; FULL and NOPORT have 1 each, in alphabetical order.
    assert drops("COUNT", "PACKETS") == EVENTS + ports(2, 1) + [NOROUTE, FULL, NOPORT]
    assert drops("FIRST", "PACKETS") == EVENTS + ports(2, 1) + [NOROUTE, NOPORT, FULL]


def test_bytes():
    # P2: 100 + 50; P3: 150.
    assert drops("FIRST", "BYTES") == EVENTS + ports(150, 150) + [NOROUTE, NOPORT, FULL]


def test_reply_in_port():
    # #1 is dropped for its ttl at 0; its reply #2 (in port P2, 64 bytes, to 20.0.0.1) has no route at 1. Both count
    # for P2. NAME and COUNT (a tie): NOROUTE before TTL; FIRST: TTL first.
    workload = """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=20.0.0.1 dst=10.0.0.1 size=100 prio=2 ttl=1
        END at=3
    """
    ttl = {"reply": "SEND", "rprio": 1}
    head = ["0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 100", "0 DROP #1 TTL", "0 REPLY #2 #1",
            "1 DROP #2 NOROUTE", "END 3", "PACKET #1 DROPPED P2 - 0 0 0", "PACKET #2 DROPPED P2 - 1 1 -"]
    out = run(spec_of(features={"ttl": ttl, "dropstats": {"order": "COUNT", "unit": "PACKETS"}}), workload)
    assert out == head + ["PORT P1 0 0 0 0 0 0", "PORT P2 1 0 0 0 0 2", "PORT P3 0 0 0 0 0 0",
                          "ROUTE 10.0.0.0/8 P1 0", "TTL 1 1", "DROPS NOROUTE 1 64", "DROPS TTL 1 100"]
    out = run(spec_of(features={"ttl": ttl, "dropstats": {"order": "FIRST", "unit": "BYTES"}}), workload)
    assert out[9] == "PORT P2 1 0 0 0 0 164"
    assert out[-2:] == ["DROPS TTL 1 100", "DROPS NOROUTE 1 64"]


def test_dropstats_smoke_and_witnesses():
    smoke(["dropstats", "ttl", "linkdown", "aging"], n_specs=10, n_workloads=10)
    found = witnessed_changes("dropstats")
    assert found.get("add", 0) >= 9, found
    assert all(n >= 7 for n in found.values()) and len(found) == 3, found
