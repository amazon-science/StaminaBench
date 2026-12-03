"""Service levels on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# 2 ports, fwd 1, FIFO, targets 2, 2 and 3. #4 arrives on P3, which the router lacks, and is dropped NOPORT with
# priority 3. #1 (200 bytes) enters P1 at 0 and is sent at 2; #2 enters at 1 and is sent from 2 to 3; #3 enters at 2
# and is sent from 3 to 4. Delays from creation: 2, 3 and 4 (#2 and #3 late); from the first FORWARD: 2, 2 and 2 (all
# met).
WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=200 prio=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=3
    PACKET at=0 in=P3 src=1.1.1.1 dst=9.9.9.4 size=100 prio=3
    END at=6
"""


def sla(start, side, **extra):
    return {"sla": {"target1": 2, "target2": 2, "target3": 3, "start": start, "side": side}, **extra}


def test_created_out():
    out = run(spec_of(ports=2, fwd=1, features=sla("CREATED", "OUT")), WORKLOAD)
    assert out[:out.index("END 6")] == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 ARRIVE #1 P2 9.9.9.1 200", "0 ARRIVE #2 P2 9.9.9.2 100",
        "0 ARRIVE #3 P2 9.9.9.3 100", "0 ARRIVE #4 P3 9.9.9.4 100", "0 DROP #4 NOPORT", "0 FORWARD #1 P1",
        "0 SEND P1 #1",
        "1 FORWARD #2 P1",
        "2 SENT P1 #1", "2 FORWARD #3 P1", "2 SEND P1 #2",
        "3 SENT P1 #2", "3 LATE #2 3", "3 SEND P1 #3",
        "4 SENT P1 #3", "4 LATE #3 4",
    ]
    # P1 sent all three: 1 met, 2 late. SLA: #1 met (prio 1), #2 late (prio 2), #3 late and #4 dropped (prio 3).
    assert out[-6:] == ["PORT P1 0 3 400 0 4 1 2", "PORT P2 3 0 0 0 0 0 0", "ROUTE 0.0.0.0/0 P1 3",
                        "SLA 1 1 0 0", "SLA 2 0 1 0", "SLA 3 0 1 1"]


def test_queued_in():
    # From the first FORWARD every delay is 2: all met, no LATE event. IN: the three sent packets arrived on P2.
    out = run(spec_of(ports=2, fwd=1, features=sla("QUEUED", "IN")), WORKLOAD)
    assert not [line for line in out if " LATE " in line]
    assert out[-6:] == ["PORT P1 0 3 400 0 4 0 0", "PORT P2 3 0 0 0 0 3 0", "ROUTE 0.0.0.0/0 P1 3",
                        "SLA 1 1 0 0", "SLA 2 1 0 0", "SLA 3 1 0 1"]


def test_priority_at_sent():
    # Marking at FORWARD gives #2 and #3 priority 1 (target 2): both late as priority 1. #4 was dropped at arrival
    # with priority 3.
    feats = sla("CREATED", "OUT", remark={"when": "FORWARD", "match": "FIRST"})
    workload = WORKLOAD.replace("ROUTE at=0 net=0.0.0.0/0 port=P1",
                                "ROUTE at=0 net=0.0.0.0/0 port=P1\nMARK at=0 net=9.9.9.0/24 prio=1")
    out = run(spec_of(ports=2, fwd=1, features=feats), workload)
    assert "3 LATE #2 3" in out and "4 LATE #3 4" in out
    assert out[-3:] == ["SLA 1 1 2 0", "SLA 2 0 0 0", "SLA 3 0 0 1"]


def test_late_after_copy():
    # Mirror at SENT: the copy of #2 (#6, after #5 of #1) asks to enter the queue of P2 right after the SENT event, and
    # the LATE event of #2 comes after the events of the copy.
    feats = sla("CREATED", "OUT", mirror={"when": "SENT", "prio": "LOW"})
    workload = WORKLOAD.replace("ROUTE at=0 net=0.0.0.0/0 port=P1",
                                "ROUTE at=0 net=0.0.0.0/0 port=P1\nMIRROR at=0 from=P1 to=P2")
    out = run(spec_of(ports=2, fwd=1, features=feats), workload)
    k = out.index("3 SENT P1 #2")
    assert out[k:k + 4] == ["3 SENT P1 #2", "3 COPY #6 #2", "3 FORWARD #6 P2", "3 LATE #2 3"]


def test_sla_smoke_and_witnesses():
    smoke(["sla", "ttl", "linkdown", "aging", "remark", "boost", "mirror", "noise"], n_specs=10, n_workloads=10)
    found = witnessed_changes("sla")
    assert found.get("add", 0) >= 9, found
    assert found.get("The delay of a sent packet is", 0) >= 7, found
    assert found.get("The service level fields of a PORT line", 0) >= 7, found
