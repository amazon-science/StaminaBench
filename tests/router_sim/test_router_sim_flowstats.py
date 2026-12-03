"""Flow statistics on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# 3 ports, fwd 2. Tick 0: #1 and #2 enter P1, #3 arrives on P4, which the router lacks (NOPORT); P1 sends #1 (1 tick)
# and then #2 (2 ticks, sent at 3). Tick 1: #4 has no route; #5 enters P1; #6 waits for the next step and has no route
# at 2. #5 begins at 3 and is still SENDING at the end.
WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=10.0.0.2 dst=10.0.0.1 size=100 prio=2
    PACKET at=0 in=P2 src=10.0.0.1 dst=10.0.0.2 size=200 prio=2
    PACKET at=0 in=P4 src=10.0.0.2 dst=10.0.0.1 size=100 prio=2
    PACKET at=1 in=P2 src=10.0.0.2 dst=11.0.0.1 size=100 prio=2
    PACKET at=1 in=P3 src=10.0.0.2 dst=10.0.0.1 size=300 prio=2
    PACKET at=1 in=P2 src=10.0.0.2 dst=11.0.0.1 size=64 prio=2
    END at=6
"""
CORE = [
    "0 ROUTE_SET 10.0.0.0/8 P1",
    "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.2 200", "0 ARRIVE #3 P4 10.0.0.1 100",
    "0 DROP #3 NOPORT", "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1",
    "1 SENT P1 #1", "1 ARRIVE #4 P2 11.0.0.1 100", "1 ARRIVE #5 P3 10.0.0.1 300", "1 ARRIVE #6 P2 11.0.0.1 64",
    "1 DROP #4 NOROUTE", "1 FORWARD #5 P1", "1 SEND P1 #2",
    "2 DROP #6 NOROUTE",
    "3 SENT P1 #2", "3 SEND P1 #5",
    "END 6",
    "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 3 1", "PACKET #3 DROPPED P4 - 0 0",
    "PACKET #4 DROPPED P2 - 1 0", "PACKET #5 SENDING P3 P1 - 2", "PACKET #6 DROPPED P2 - 2 1",
    "PORT P1 0 2 300 0 6", "PORT P2 4 0 0 0 0", "PORT P3 1 0 0 0 0",
    "ROUTE 10.0.0.0/8 P1 3",
]
# ONEWAY: 10.0.0.2 -> 10.0.0.1 holds #1 (sent, 100 bytes), #3 (dropped) and #5 (SENDING: only in packets);
# 10.0.0.1 -> 10.0.0.2 holds #2 (sent, 200 bytes); 10.0.0.2 -> 11.0.0.1 holds #4 and #6 (both dropped).
A = "FLOW 10.0.0.2 10.0.0.1 3 1 1 100"
B = "FLOW 10.0.0.1 10.0.0.2 1 1 0 200"
C = "FLOW 10.0.0.2 11.0.0.1 2 0 2 0"


def flows(pair, order):
    return run(spec_of(features={"flowstats": {"pair": pair, "order": order}}), WORKLOAD)


def test_oneway_orders():
    # FIRST: by the first packets #1, #2, #4. ADDRESS: 10.0.0.1 first; then of the two flows from 10.0.0.2 the one to
    # 10.0.0.1. COUNT: 3, 2, 1 packets.
    assert flows("ONEWAY", "FIRST") == CORE + [A, B, C]
    assert flows("ONEWAY", "ADDRESS") == CORE + [B, A, C]
    assert flows("ONEWAY", "COUNT") == CORE + [A, C, B]


def test_bothways():
    # BOTHWAYS: #1, #2, #3 and #5 are one flow, written with the smaller address 10.0.0.1 first: 4 packets, #1 and #2
    # sent (300 bytes), #3 dropped. The flow of 10.0.0.2 and 11.0.0.1 keeps its order. COUNT: 4 before 2.
    ab = "FLOW 10.0.0.1 10.0.0.2 4 2 1 300"
    assert flows("BOTHWAYS", "COUNT") == CORE + [ab, C]
    assert flows("BOTHWAYS", "ADDRESS") == CORE + [ab, C]


REPLY_WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=10.0.0.5 dst=10.0.0.9 size=100 prio=2 ttl=1
    END at=3
"""


def test_reply_flows():
    # #1 is dropped for its ttl at 0 and answered by the reply #2 from 10.0.0.9 to 10.0.0.5 (64 bytes), which is
    # forwarded at 1 and sent at 2. ONEWAY: two flows, by their first packets; BOTHWAYS: one flow of 2 packets.
    events = ["0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.9 100", "0 DROP #1 TTL", "0 REPLY #2 #1",
              "1 FORWARD #2 P1", "1 SEND P1 #2", "2 SENT P1 #2", "END 3",
              "PACKET #1 DROPPED P2 - 0 0 0", "PACKET #2 SENT P2 P1 2 1 -",
              "PORT P1 0 1 64 0 1", "PORT P2 1 0 0 0 0", "PORT P3 0 0 0 0 0", "ROUTE 10.0.0.0/8 P1 1", "TTL 1 1"]
    ttl = {"reply": "SEND", "rprio": 1}
    out = run(spec_of(features={"ttl": ttl, "flowstats": {"pair": "ONEWAY", "order": "FIRST"}}), REPLY_WORKLOAD)
    assert out == events + ["FLOW 10.0.0.5 10.0.0.9 1 0 1 0", "FLOW 10.0.0.9 10.0.0.5 1 1 0 64"]
    out = run(spec_of(features={"ttl": ttl, "flowstats": {"pair": "BOTHWAYS", "order": "FIRST"}}), REPLY_WORKLOAD)
    assert out == events + ["FLOW 10.0.0.5 10.0.0.9 2 1 1 64"]


def test_flowstats_smoke_and_witnesses():
    smoke(["flowstats", "ttl", "linkdown", "aging"], n_specs=10, n_workloads=10)
    found = witnessed_changes("flowstats")
    assert found.get("add", 0) >= 9, found
    assert all(n >= 7 for n in found.values()) and len(found) == 3, found
