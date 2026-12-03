"""Egress filters (egress) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_egress_deny_next():
    # #1 matches both filters of P1; the first in list order, 10.1.0.0/16, gets the hit, and #1 is dropped FILTERED
    # when P1 takes it; under NEXT P1 takes #2 in the same step and sends it. The second FILTER with the same network
    # and the FILTER for P4, which the router lacks, fail. At tick 2 the first filter is removed (an UNFILTER of a
    # network that P1 has no filter with fails), and #3 matches 10.1.2.0/24.
    spec = spec_of(features={"egress": {"mode": "DENY", "again": "NEXT"}})
    out = run(spec, """
        FILTER at=0 port=P1 net=10.1.0.0/16
        FILTER at=0 port=P1 net=10.1.0.0/16
        FILTER at=0 port=P1 net=10.1.2.0/24
        FILTER at=0 port=P4 net=10.0.0.0/8
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.2.3 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.2.0.1 size=100 prio=2
        UNFILTER at=2 port=P1 net=10.1.0.0/16
        UNFILTER at=2 port=P1 net=10.9.0.0/16
        PACKET at=2 in=P3 src=1.1.1.1 dst=10.1.2.4 size=100 prio=2
        END at=4
    """)
    assert out == [
        "0 FILTER_SET P1 10.1.0.0/16", "0 FILTER_FAILED P1 10.1.0.0/16", "0 FILTER_SET P1 10.1.2.0/24",
        "0 FILTER_FAILED P4 10.0.0.0/8", "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P3 10.1.2.3 100", "0 ARRIVE #2 P3 10.2.0.1 100", "0 FORWARD #1 P1", "0 FORWARD #2 P1",
        "0 DROP #1 FILTERED", "0 SEND P1 #2",
        "1 SENT P1 #2",
        "2 FILTER_GONE P1 10.1.0.0/16", "2 FILTER_FAILED P1 10.9.0.0/16", "2 ARRIVE #3 P3 10.1.2.4 100",
        "2 FORWARD #3 P1", "2 DROP #3 FILTERED",
        "END 4",
        "PACKET #1 DROPPED P3 P1 0 0", "PACKET #2 SENT P3 P1 1 0", "PACKET #3 DROPPED P3 P1 2 0",
        "PORT P1 0 1 100 2 1 2", "PORT P2 0 0 0 0 0 0", "PORT P3 3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
        "FILTER P1 10.1.2.0/24 1",
    ]


def test_egress_allow_wait():
    # Under ALLOW, P1 has a filter and #1 matches none, so it is filtered; under WAIT P1 begins nothing more at tick
    # 0 and sends #2, which its filter matches, at tick 1. P2 has no filter and sends #3.
    spec = spec_of(fwd=3, features={"egress": {"mode": "ALLOW", "again": "WAIT"}})
    out = run(spec, """
        FILTER at=0 port=P1 net=10.1.0.0/16
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.2.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        END at=4
    """)
    assert out == [
        "0 FILTER_SET P1 10.1.0.0/16", "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2",
        "0 ARRIVE #1 P3 10.2.0.1 100", "0 ARRIVE #2 P3 10.1.0.1 100", "0 ARRIVE #3 P3 20.0.0.1 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P2",
        "0 DROP #1 FILTERED", "0 SEND P2 #3",
        "1 SENT P2 #3", "1 SEND P1 #2",
        "2 SENT P1 #2",
        "END 4",
        "PACKET #1 DROPPED P3 P1 0 0", "PACKET #2 SENT P3 P1 2 1", "PACKET #3 SENT P3 P2 1 0",
        "PORT P1 0 1 100 1 1 1", "PORT P2 0 1 100 0 1 0", "PORT P3 3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2", "ROUTE 20.0.0.0/8 P2 1",
        "FILTER P1 10.1.0.0/16 1",
    ]


def test_egress_lag_partner_queue():
    # P2 takes #2 from the queue of P1, its partner, and checks it against its own filter: #2 is dropped from P1's
    # queue, P1 stays its out port (P1's dropped grows) and P2's filtered grows; under NEXT P2 then takes #3.
    spec = spec_of(fwd=3, features={"lag": {"share": "BOTH", "when": "ALWAYS"},
                                    "egress": {"mode": "DENY", "again": "NEXT"}})
    out = run(spec, """
        BOND at=0 port=P1 with=P2
        FILTER at=0 port=P2 net=10.0.0.2/32
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        END at=4
    """)
    assert out == [
        "0 BONDED P1 P2", "0 FILTER_SET P2 10.0.0.2/32", "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P3 10.0.0.1 200", "0 ARRIVE #2 P3 10.0.0.2 100", "0 ARRIVE #3 P3 10.0.0.3 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1",
        "0 SEND P1 #1", "0 DROP #2 FILTERED", "0 SEND P2 #3",
        "1 SENT P2 #3",
        "2 SENT P1 #1",
        "END 4",
        "PACKET #1 SENT P3 P1 2 0", "PACKET #2 DROPPED P3 P1 0 0", "PACKET #3 SENT P3 P2 1 0",
        "PORT P1 0 1 200 1 2 P2 0 0", "PORT P2 0 1 100 0 1 P1 1 1", "PORT P3 3 0 0 0 0 - 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
        "FILTER P2 10.0.0.2/32 1",
    ]


def test_egress_shaper_hold():
    # The credit is 400. #1 (300 bytes) fits it and is filtered, which takes no credit; under NEXT P1 takes #2 (500
    # bytes), which is larger than the credit, so P1 is held, at tick 0 and again at tick 1.
    spec = spec_of(buffer=1000, features={"shaper": {"burst": 400, "fill": 50, "skip": "HOLD"},
                                          "egress": {"mode": "DENY", "again": "NEXT"}})
    out = run(spec, """
        FILTER at=0 port=P1 net=10.0.0.1/32
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=500 prio=2
        END at=2
    """)
    assert out == [
        "0 FILTER_SET P1 10.0.0.1/32", "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P3 10.0.0.1 300", "0 ARRIVE #2 P3 10.0.0.2 500", "0 FORWARD #1 P1", "0 FORWARD #2 P1",
        "0 DROP #1 FILTERED",
        "END 2",
        "PACKET #1 DROPPED P3 P1 0 0", "PACKET #2 QUEUED P3 P1 - 2",
        "PORT P1 0 0 0 1 0 400 2 1", "PORT P2 0 0 0 0 0 400 0 0", "PORT P3 2 0 0 0 0 400 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
        "FILTER P1 10.0.0.1/32 1",
    ]


def test_egress_smoke_and_witnesses():
    smoke(["egress", "lag", "shaper", "llq", "drr", "roundrobin", "wrr", "fairsrc", "cutthrough", "mirror",
           "pause"], n_specs=10, n_workloads=10)
    found = witnessed_changes("egress")
    assert found.get("add", 0) >= 8, found
    assert found.get("A port", 0) + found.get("A port that has filters", 0) >= 6, found
    assert found.get("A port that drops a packet for its filters", 0) >= 5, found
