"""Ingress limits (ingresscap) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P2
    PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
    PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
    PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.5 size=100 prio=2
    END at=4
"""


def test_tail():
    # Limit 2: when #4 and #5 arrive, P1 has 2 waiting packets (#1, #2), so TAIL drops them. #3 arrives on P2, which
    # has none. fwd 1 takes one packet per tick in FIFO order: #1, #2, #3, each sent in one tick.
    out = run(spec_of(ports=2, fwd=1, features={"ingresscap": {"limit": 2, "drop": "TAIL"}}), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P2", "0 ARRIVE #1 P1 9.9.9.1 100", "0 ARRIVE #2 P1 9.9.9.2 100",
        "0 ARRIVE #3 P2 9.9.9.3 100", "0 ARRIVE #4 P1 9.9.9.4 100", "0 DROP #4 INGRESS",
        "0 ARRIVE #5 P1 9.9.9.5 100", "0 DROP #5 INGRESS", "0 FORWARD #1 P2", "0 SEND P2 #1",
        "1 SENT P2 #1", "1 FORWARD #2 P2", "1 SEND P2 #2",
        "2 SENT P2 #2", "2 FORWARD #3 P2", "2 SEND P2 #3",
        "3 SENT P2 #3",
        "END 4",
        "PACKET #1 SENT P1 P2 1 0", "PACKET #2 SENT P1 P2 2 1", "PACKET #3 SENT P2 P2 3 2",
        "PACKET #4 DROPPED P1 - 0 0", "PACKET #5 DROPPED P1 - 0 0",
        "PORT P1 4 0 0 0 0 2", "PORT P2 1 3 300 0 3 0",
        "ROUTE 0.0.0.0/0 P2 3",
    ]


def test_head():
    # HEAD: #4 makes the oldest waiting packet of P1, #1, be dropped; #5 then finds #2 and #4 and drops #2. #3 (P2)
    # is first in FIFO order, then #4 and #5.
    out = run(spec_of(ports=2, fwd=1, features={"ingresscap": {"limit": 2, "drop": "HEAD"}}), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P2", "0 ARRIVE #1 P1 9.9.9.1 100", "0 ARRIVE #2 P1 9.9.9.2 100",
        "0 ARRIVE #3 P2 9.9.9.3 100", "0 ARRIVE #4 P1 9.9.9.4 100", "0 DROP #1 INGRESS",
        "0 ARRIVE #5 P1 9.9.9.5 100", "0 DROP #2 INGRESS", "0 FORWARD #3 P2", "0 SEND P2 #3",
        "1 SENT P2 #3", "1 FORWARD #4 P2", "1 SEND P2 #4",
        "2 SENT P2 #4", "2 FORWARD #5 P2", "2 SEND P2 #5",
        "3 SENT P2 #5",
        "END 4",
        "PACKET #1 DROPPED P1 - 0 0", "PACKET #2 DROPPED P1 - 0 0", "PACKET #3 SENT P2 P2 1 0",
        "PACKET #4 SENT P1 P2 2 1", "PACKET #5 SENT P1 P2 3 2",
        "PORT P1 4 0 0 0 0 2", "PORT P2 1 3 300 0 3 0",
        "ROUTE 0.0.0.0/0 P2 3",
    ]


def test_lowest_reply_and_down():
    # Ingress PRIORITY, fwd 1. Tick 0: #1 (ttl 1) is taken first and dropped; its reply #3 (prio 3) waits on P1 with
    # #2 (prio 3). Tick 1: #4 (prio 3) finds no waiting packet of lower priority and is dropped; #5 (prio 2) finds
    # two of prio 3 and drops the one with the largest number, the reply #3. #6 (prio 1, P2) is forwarded first. Tick
    # 2: P1 goes down, and #7 is dropped DOWN, not checked against the limit (P1 still has #2 and #5 waiting).
    spec = spec_of(ports=2, fwd=1, ingress="PRIORITY", features={
        "ttl": {"reply": "SEND", "rprio": 3},
        "ingresscap": {"limit": 2, "drop": "LOWEST"},
        "linkdown": {"queue": "KEEP", "routes": "KEEP"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P2
        PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2 ttl=1
        PACKET at=0 in=P1 src=1.1.1.1 dst=9.9.9.2 size=100 prio=3
        PACKET at=1 in=P1 src=1.1.1.1 dst=9.9.9.3 size=100 prio=3
        PACKET at=1 in=P1 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.6 size=100 prio=1
        DOWN at=2 port=P1
        PACKET at=2 in=P1 src=1.1.1.1 dst=9.9.9.7 size=100 prio=1
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P2", "0 ARRIVE #1 P1 9.9.9.1 100", "0 ARRIVE #2 P1 9.9.9.2 100", "0 DROP #1 TTL",
        "0 REPLY #3 #1",
        "1 ARRIVE #4 P1 9.9.9.3 100", "1 DROP #4 INGRESS", "1 ARRIVE #5 P1 9.9.9.4 100", "1 DROP #3 INGRESS",
        "1 ARRIVE #6 P2 9.9.9.6 100", "1 FORWARD #6 P2", "1 SEND P2 #6",
        "2 SENT P2 #6", "2 LINK_DOWN P1", "2 ARRIVE #7 P1 9.9.9.7 100", "2 DROP #7 DOWN", "2 FORWARD #5 P2",
        "2 SEND P2 #5",
        "3 SENT P2 #5", "3 FORWARD #2 P2", "3 SEND P2 #2",
        "4 SENT P2 #2",
        "END 5",
        "PACKET #1 DROPPED P1 - 0 0 0", "PACKET #2 SENT P1 P2 4 3 -", "PACKET #3 DROPPED P1 - 1 1 -",
        "PACKET #4 DROPPED P1 - 1 0 -", "PACKET #5 SENT P1 P2 3 1 -", "PACKET #6 SENT P2 P2 2 0 -",
        "PACKET #7 DROPPED P1 - 2 0 -",
        "PORT P1 5 0 0 0 0 2 3", "PORT P2 1 3 300 0 3 0 0",
        "ROUTE 0.0.0.0/0 P2 3",
        "TTL 1 1",
    ]


def test_ingresscap_smoke_and_witnesses():
    smoke(["ingresscap", "ttl", "linkdown", "aging"])
    found = witnessed_changes("ingresscap")
    assert found.get("add", 0) >= 7, found
    assert found.get("The ingress limit of a port is", 0) >= 5, found
    drop = sum(n for key, n in found.items() if key.startswith("A packet that arrives on a port at its ingress"))
    assert drop >= 14, found  # two changes of `drop` per spec
