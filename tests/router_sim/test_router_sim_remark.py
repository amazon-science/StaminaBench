"""Priority marking (remark) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# Rules: 10.0.0.0/8 prio 1, then 10.1.0.0/16 prio 3; at 1 the first rule changes to prio 3 and keeps its place.
WORKLOAD = """
    MARK at=0 net=10.0.0.0/8 prio=1
    MARK at=0 net=10.1.0.0/16 prio=3
    ROUTE at=0 net=0.0.0.0/0 port=P2
    PACKET at=0 in=P1 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
    PACKET at=0 in=P1 src=1.1.1.1 dst=10.1.0.1 size=100 prio=3
    PACKET at=0 in=P1 src=1.1.1.1 dst=10.2.0.1 size=100 prio=1
    MARK at=1 net=10.0.0.0/8 prio=3
    PACKET at=1 in=P1 src=1.1.1.1 dst=10.1.0.2 size=100 prio=1
    END at=5
"""


def marking(when, match):
    return spec_of(fwd=1, ingress="PRIORITY", features={"remark": {"when": when, "match": match}})


def test_arrival_first():
    # ARRIVAL, FIRST: #1 matches no rule. #2 (10.1.0.1) takes the first rule, 10.0.0.0/8, prio 1. #3 matches it with
    # prio 1 already: no event. #4 at 1 takes the first rule, now prio 3. The PRIORITY ingress order sees the new
    # priorities: #2 (1) at 0, #3 (1) at 1, #1 (2) at 2, #4 (3) at 3.
    out = run(marking("ARRIVAL", "FIRST"), WORKLOAD)
    assert out == [
        "0 MARK_SET 10.0.0.0/8 1", "0 MARK_SET 10.1.0.0/16 3", "0 ROUTE_SET 0.0.0.0/0 P2",
        "0 ARRIVE #1 P1 20.0.0.1 100", "0 ARRIVE #2 P1 10.1.0.1 100", "0 REMARK #2 1", "0 ARRIVE #3 P1 10.2.0.1 100",
        "0 FORWARD #2 P2", "0 SEND P2 #2",
        "1 SENT P2 #2", "1 MARK_SET 10.0.0.0/8 3", "1 ARRIVE #4 P1 10.1.0.2 100", "1 REMARK #4 3",
        "1 FORWARD #3 P2", "1 SEND P2 #3",
        "2 SENT P2 #3", "2 FORWARD #1 P2", "2 SEND P2 #1",
        "3 SENT P2 #1", "3 FORWARD #4 P2", "3 SEND P2 #4",
        "4 SENT P2 #4",
        "END 5",
        "PACKET #1 SENT P1 P2 3 2 2", "PACKET #2 SENT P1 P2 1 0 1", "PACKET #3 SENT P1 P2 2 1 1",
        "PACKET #4 SENT P1 P2 4 2 3",
        "PORT P1 4 0 0 0 0", "PORT P2 0 4 400 0 4", "PORT P3 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P2 4",
        "MARK 10.0.0.0/8 3 3", "MARK 10.1.0.0/16 3 0",
    ]


def test_forward_longest():
    # FORWARD, LONGEST: the ingress order uses the priorities of the commands. Tick 0: #3 (1) first; its rule is
    # 10.0.0.0/8 (prio 1): no change. Tick 1: #4 (1) first; its rule is 10.1.0.0/16 (prio 3): REMARK. Tick 2: #1
    # (2), no rule. Tick 3: #2, rule 10.1.0.0/16 with its own prio 3. #4 is forwarded and sent at 1: wait 0.
    out = run(marking("FORWARD", "LONGEST"), WORKLOAD)
    assert out == [
        "0 MARK_SET 10.0.0.0/8 1", "0 MARK_SET 10.1.0.0/16 3", "0 ROUTE_SET 0.0.0.0/0 P2",
        "0 ARRIVE #1 P1 20.0.0.1 100", "0 ARRIVE #2 P1 10.1.0.1 100", "0 ARRIVE #3 P1 10.2.0.1 100",
        "0 FORWARD #3 P2", "0 SEND P2 #3",
        "1 SENT P2 #3", "1 MARK_SET 10.0.0.0/8 3", "1 ARRIVE #4 P1 10.1.0.2 100", "1 REMARK #4 3",
        "1 FORWARD #4 P2", "1 SEND P2 #4",
        "2 SENT P2 #4", "2 FORWARD #1 P2", "2 SEND P2 #1",
        "3 SENT P2 #1", "3 FORWARD #2 P2", "3 SEND P2 #2",
        "4 SENT P2 #2",
        "END 5",
        "PACKET #1 SENT P1 P2 3 2 2", "PACKET #2 SENT P1 P2 4 3 3", "PACKET #3 SENT P1 P2 1 0 1",
        "PACKET #4 SENT P1 P2 2 0 3",
        "PORT P1 4 0 0 0 0", "PORT P2 0 4 400 0 4", "PORT P3 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P2 4",
        "MARK 10.0.0.0/8 3 1", "MARK 10.1.0.0/16 3 2",
    ]


REPLY_WORKLOAD = """
    DOWN at=0 port=P3
    MARK at=0 net=1.0.0.0/8 prio=1
    ROUTE at=0 net=0.0.0.0/0 port=P2
    PACKET at=0 in=P1 src=1.1.1.1 dst=1.2.3.4 size=100 prio=2 ttl=1
    PACKET at=0 in=P3 src=5.5.5.5 dst=1.9.9.9 size=100 prio=3
    END at=4
"""


def reply_spec(when):
    return spec_of(features={"ttl": {"reply": "SEND", "rprio": 3}, "remark": {"when": when, "match": "FIRST"},
                             "linkdown": {"queue": "KEEP", "routes": "KEEP"}})


def test_arrival_reply_and_down():
    # ARRIVAL: #1 is marked (prio 1) right after its ARRIVE event. #2 arrives on the DOWN port P3 and is dropped
    # before it is marked: the rule's matched count stays 1. The reply #3 (to 1.1.1.1, prio 3) has no ARRIVE event and
    # is never marked.
    out = run(reply_spec("ARRIVAL"), REPLY_WORKLOAD)
    assert out == [
        "0 LINK_DOWN P3", "0 MARK_SET 1.0.0.0/8 1", "0 ROUTE_SET 0.0.0.0/0 P2", "0 ARRIVE #1 P1 1.2.3.4 100",
        "0 REMARK #1 1", "0 ARRIVE #2 P3 1.9.9.9 100", "0 DROP #2 DOWN", "0 DROP #1 TTL", "0 REPLY #3 #1",
        "1 FORWARD #3 P2", "1 SEND P2 #3",
        "2 SENT P2 #3",
        "END 4",
        "PACKET #1 DROPPED P1 - 0 0 0 1", "PACKET #2 DROPPED P3 - 0 0 - 3", "PACKET #3 SENT P1 P2 2 1 - 3",
        "PORT P1 1 0 0 0 0 0", "PORT P2 0 1 64 0 1 0", "PORT P3 1 0 0 0 0 4",
        "ROUTE 0.0.0.0/0 P2 1",
        "TTL 1 1",
        "MARK 1.0.0.0/8 1 1",
    ]


def test_forward_reply():
    # FORWARD: the ttl rule comes first, so #1 is dropped before it is marked. The reply #3 is marked when the
    # forwarding step of tick 1 takes it: 1.1.1.1 matches 1.0.0.0/8, prio 3 becomes 1.
    out = run(reply_spec("FORWARD"), REPLY_WORKLOAD)
    assert out[:10] == [
        "0 LINK_DOWN P3", "0 MARK_SET 1.0.0.0/8 1", "0 ROUTE_SET 0.0.0.0/0 P2", "0 ARRIVE #1 P1 1.2.3.4 100",
        "0 ARRIVE #2 P3 1.9.9.9 100", "0 DROP #2 DOWN", "0 DROP #1 TTL", "0 REPLY #3 #1",
        "1 REMARK #3 1", "1 FORWARD #3 P2",
    ]
    assert "PACKET #1 DROPPED P1 - 0 0 0 2" in out and "PACKET #3 SENT P1 P2 2 1 - 1" in out
    assert out[-1] == "MARK 1.0.0.0/8 1 1"


def test_remark_smoke_and_witnesses():
    smoke(["remark", "ingresscap", "ratelimit", "ttl", "linkdown"])
    found = witnessed_changes("remark")
    assert found.get("add", 0) >= 7, found
    assert found.get("Packets are", 0) >= 6, found
    assert found.get("The marking rule of a packet is", 0) >= 6, found
