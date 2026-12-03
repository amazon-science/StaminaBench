"""Route metrics (metric) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

TIE_WORKLOAD = """
    ROUTE at=0 net=10.1.2.0/24 port=P3 metric=2
    ROUTE at=0 net=10.0.0.0/8 port=P1 metric=2
    ROUTE at=0 net=10.1.0.0/16 port=P2 metric=5
    PACKET at=0 in=P1 src=1.1.1.1 dst=10.1.2.3 size=100 prio=2
    PACKET at=0 in=P1 src=1.1.1.1 dst=10.1.9.9 size=100 prio=2
    ROUTE at=1 net=10.1.0.0/16 port=P2
    PACKET at=1 in=P1 src=1.1.1.1 dst=10.1.9.9 size=100 prio=2
    END at=3
"""


def metric_spec(tie, load, **core):
    return spec_of(lookup="METRIC", features={"metric": {"tie": tie, "load": load}}, **core)


def test_metric_tie_longest():
    # #1 matches the three routes, with costs 2, 2 and 5: of the two of cost 2, LONGEST takes 10.1.2.0/24 (P3). #2
    # matches 10.0.0.0/8 (2) and 10.1.0.0/16 (5): P1. The ROUTE at tick 1 has no key `metric`, so 10.1.0.0/16 has
    # the metric 1 from then on, and #3 takes it (P2).
    out = run(metric_spec("LONGEST", "NONE"), TIE_WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.1.2.0/24 P3", "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2",
        "0 ARRIVE #1 P1 10.1.2.3 100", "0 ARRIVE #2 P1 10.1.9.9 100", "0 FORWARD #1 P3", "0 FORWARD #2 P1",
        "0 SEND P1 #2", "0 SEND P3 #1",
        "1 SENT P1 #2", "1 SENT P3 #1", "1 ROUTE_SET 10.1.0.0/16 P2", "1 ARRIVE #3 P1 10.1.9.9 100",
        "1 FORWARD #3 P2", "1 SEND P2 #3",
        "2 SENT P2 #3",
        "END 3",
        "PACKET #1 SENT P1 P3 1 0", "PACKET #2 SENT P1 P1 1 0", "PACKET #3 SENT P1 P2 2 0",
        "PORT P1 3 1 100 0 1", "PORT P2 0 1 100 0 1", "PORT P3 0 1 100 0 1",
        "ROUTE 10.1.2.0/24 P3 1 2", "ROUTE 10.0.0.0/8 P1 1 2", "ROUTE 10.1.0.0/16 P2 1 1",
    ]


def test_metric_tie_newest():
    # NEWEST: of the two routes of cost 2, #1 takes 10.0.0.0/8, route 2, so both packets of tick 0 go to P1, and #2
    # waits one tally step in the queue.
    out = run(metric_spec("NEWEST", "NONE"), TIE_WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.1.2.0/24 P3", "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2",
        "0 ARRIVE #1 P1 10.1.2.3 100", "0 ARRIVE #2 P1 10.1.9.9 100", "0 FORWARD #1 P1", "0 FORWARD #2 P1",
        "0 SEND P1 #1",
        "1 SENT P1 #1", "1 ROUTE_SET 10.1.0.0/16 P2", "1 ARRIVE #3 P1 10.1.9.9 100", "1 FORWARD #3 P2",
        "1 SEND P1 #2", "1 SEND P2 #3",
        "2 SENT P1 #2", "2 SENT P2 #3",
        "END 3",
        "PACKET #1 SENT P1 P1 1 0", "PACKET #2 SENT P1 P1 2 1", "PACKET #3 SENT P1 P2 2 0",
        "PORT P1 3 2 200 0 2", "PORT P2 0 1 100 0 1", "PORT P3 0 0 0 0 0",
        "ROUTE 10.1.2.0/24 P3 0 2", "ROUTE 10.0.0.0/8 P1 2 2", "ROUTE 10.1.0.0/16 P2 1 1",
    ]


LOAD_WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1 metric=1
    ROUTE at=0 net=10.1.0.0/16 port=P2 metric=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.2 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.3 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.4 size=100 prio=2
    END at=4
"""


def test_metric_load_queue():
    # QUEUE, fwd 4, the forwarding step before the sending step. Costs of 10.0.0.0/8 and 10.1.0.0/16 for each packet:
    # #1: 1 + 0 and 2 + 0, P1. #2: 1 + 1 and 2 + 0, a tie, LONGEST: P2. #3: 1 + 1 and 2 + 1: P1. #4: 1 + 2 and 2 + 1,
    # a tie: P2.
    out = run(metric_spec("LONGEST", "QUEUE", fwd=4), LOAD_WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2",
        "0 ARRIVE #1 P3 10.1.0.1 100", "0 ARRIVE #2 P3 10.1.0.2 100", "0 ARRIVE #3 P3 10.1.0.3 100",
        "0 ARRIVE #4 P3 10.1.0.4 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P2", "0 FORWARD #3 P1", "0 FORWARD #4 P2", "0 SEND P1 #1", "0 SEND P2 #2",
        "1 SENT P1 #1", "1 SENT P2 #2", "1 SEND P1 #3", "1 SEND P2 #4",
        "2 SENT P1 #3", "2 SENT P2 #4",
        "END 4",
        "PACKET #1 SENT P3 P1 1 0", "PACKET #2 SENT P3 P2 1 0", "PACKET #3 SENT P3 P1 2 1",
        "PACKET #4 SENT P3 P2 2 1",
        "PORT P1 0 2 200 0 2", "PORT P2 0 2 200 0 2", "PORT P3 4 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2 1", "ROUTE 10.1.0.0/16 P2 2 2",
    ]


def test_metric_load_none_and_core_lookup():
    # NONE: 10.0.0.0/8 always costs 1, so the four packets go to P1. Under the core lookup rule LONGEST the metrics
    # do not matter: the four go to 10.1.0.0/16 (P2), and the report still shows the metrics.
    out = run(metric_spec("LONGEST", "NONE", fwd=4), LOAD_WORKLOAD)
    assert out[6:10] == ["0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1"]
    out = run(spec_of(fwd=4, features={"metric": {"tie": "LONGEST", "load": "QUEUE"}}), LOAD_WORKLOAD)
    assert out[6:10] == ["0 FORWARD #1 P2", "0 FORWARD #2 P2", "0 FORWARD #3 P2", "0 FORWARD #4 P2"]
    assert out[-2:] == ["ROUTE 10.0.0.0/8 P1 0 1", "ROUTE 10.1.0.0/16 P2 4 2"]


def test_metric_with_null_routes():
    # The NULL sets the metric 4 of its new route. #1: 10.0.0.0/8 costs 3 + 0, the null route 4: P1. #2: 3 + 1
    # (#1 is queued at P1) against 4, the null route having no queue; NEWEST takes the null route, and #2 is dropped.
    spec = spec_of(lookup="METRIC", features={"metric": {"tie": "NEWEST", "load": "QUEUE"},
                                              "blackhole": {"reply": "NONE"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 metric=3
        NULL at=0 net=10.1.0.0/16 metric=4
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.1.0.2 size=100 prio=2
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 null", "0 ARRIVE #1 P2 10.1.0.1 100",
        "0 ARRIVE #2 P2 10.1.0.2 100", "0 FORWARD #1 P1", "0 DROP #2 NULLED", "0 SEND P1 #1",
        "1 SENT P1 #1",
        "END 3",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 DROPPED P2 - 0 0",
        "PORT P1 0 1 100 0 1", "PORT P2 2 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1 3", "ROUTE 10.1.0.0/16 null 1 4",
        "BLACKHOLE 1 0",
    ]


def test_metric_smoke_and_witnesses():
    smoke(["metric", "linkdown", "unroute", "ecmp", "blackhole"])
    found = witnessed_changes("metric")
    assert found.get("add", 0) >= 7, found
    assert found.get("Of routes of equal cost, the lookup rule `METRIC`", 0) >= 5, found
    assert sum(n for key, n in found.items() if key.startswith("The cost of a route")) >= 5, found
