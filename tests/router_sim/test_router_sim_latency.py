"""Latency on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# 2 ports, fwd 2, rate 100. Tick 0: #1 and #2 enter P1, #3 waits; P1 sends #1 (1 tick). Tick 1: #3 enters P1, P1
# sends #2 (3 ticks, sent at 4). Tick 2: #4 arrives and enters P1. P1 sends #3 at 4 (sent at 5) and #4 at 5, which is
# still SENDING when the run ends at 6.
WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=300 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
    PACKET at=2 in=P1 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
    END at=6
"""
EVENTS = [
    "0 ROUTE_SET 0.0.0.0/0 P1", "0 ARRIVE #1 P2 9.9.9.1 100", "0 ARRIVE #2 P2 9.9.9.2 300",
    "0 ARRIVE #3 P2 9.9.9.3 100", "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1",
    "1 SENT P1 #1", "1 FORWARD #3 P1", "1 SEND P1 #2",
    "2 ARRIVE #4 P1 9.9.9.4 100", "2 FORWARD #4 P1",
    "4 SENT P1 #2", "4 SEND P1 #3",
    "5 SENT P1 #3", "5 SEND P1 #4",
    "END 6",
]


def lines(latencies, p1):
    packets = ["PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 4 1", "PACKET #3 SENT P2 P1 5 4",
               "PACKET #4 SENDING P1 P1 - 3"]
    return (EVENTS + [f"{line} {lat}" for line, lat in zip(packets, latencies)]
            + [f"PORT P1 1 3 500 0 6 {p1}", "PORT P2 3 0 0 0 0 - -", "ROUTE 0.0.0.0/0 P1 4"])


def test_created():
    # CREATED: #1 1 - 0, #2 4 - 0, #3 5 - 0; #4 is not sent. P1: largest 5, mean ⌊10 / 3⌋ = 3, median: sorted 1, 4, 5,
    # place ⌈3 / 2⌉ = 2 gives 4. P2 sent nothing.
    out = run(spec_of(ports=2, features={"latency": {"start": "CREATED", "stat": "MEAN"}}), WORKLOAD)
    assert out == lines([1, 4, 5, "-"], "5 3")
    out = run(spec_of(ports=2, features={"latency": {"start": "CREATED", "stat": "MEDIAN"}}), WORKLOAD)
    assert out == lines([1, 4, 5, "-"], "5 4")


def test_queued():
    # QUEUED: #3 entered its queue at 1, so its latency is 5 - 1 = 4. P1: 1, 4, 4: largest 4, mean ⌊9 / 3⌋ = 3,
    # median 4.
    out = run(spec_of(ports=2, features={"latency": {"start": "QUEUED", "stat": "MEAN"}}), WORKLOAD)
    assert out == lines([1, 4, 4, "-"], "4 3")
    out = run(spec_of(ports=2, features={"latency": {"start": "QUEUED", "stat": "MEDIAN"}}), WORKLOAD)
    assert out == lines([1, 4, 4, "-"], "4 4")


EVEN_WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=300 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=200 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.4 size=500 prio=2
    END at=12
"""


def test_even_median():
    # fwd 4, buffer 1200: all four enter P1 at 0 and are sent at 1, 4, 6 and 11. Latencies 1, 4, 6, 11: the median
    # is at place ⌈4 / 2⌉ = 2, 4; the mean is ⌊22 / 4⌋ = 5. P1 is busy in the tally steps of ticks 0 to 10.
    spec = spec_of(ports=2, fwd=4, buffer=1200, features={"latency": {"start": "CREATED", "stat": "MEDIAN"}})
    out = run(spec, EVEN_WORKLOAD)
    assert out[-3] == "PORT P1 0 4 1100 0 11 11 4"
    assert [line.split()[-1] for line in out if line.startswith("PACKET")] == ["1", "4", "6", "11"]
    spec = spec_of(ports=2, fwd=4, buffer=1200, features={"latency": {"start": "CREATED", "stat": "MEAN"}})
    assert run(spec, EVEN_WORKLOAD)[-3] == "PORT P1 0 4 1100 0 11 11 5"


def test_reply_latency():
    # The reply #2 is created in the forwarding step of tick 0, enters P1 at 1 and is sent at 2: latency 2 from its
    # creation, 1 from its queue.
    workload = """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=10.0.0.5 dst=10.0.0.9 size=100 prio=2 ttl=1
        END at=3
    """
    ttl = {"reply": "SEND", "rprio": 1}
    out = run(spec_of(features={"ttl": ttl, "latency": {"start": "CREATED", "stat": "MEAN"}}), workload)
    assert out[8:12] == ["PACKET #1 DROPPED P2 - 0 0 0 -", "PACKET #2 SENT P2 P1 2 1 - 2", "PORT P1 0 1 64 0 1 2 2",
                         "PORT P2 1 0 0 0 0 - -"]
    out = run(spec_of(features={"ttl": ttl, "latency": {"start": "QUEUED", "stat": "MEAN"}}), workload)
    assert out[9:11] == ["PACKET #2 SENT P2 P1 2 1 - 1", "PORT P1 0 1 64 0 1 1 1"]


def test_latency_smoke_and_witnesses():
    smoke(["latency", "ttl", "linkdown", "aging"], n_specs=10, n_workloads=10)
    found = witnessed_changes("latency")
    assert found.get("add", 0) >= 9, found
    assert all(n >= 7 for n in found.values()) and len(found) == 3, found
