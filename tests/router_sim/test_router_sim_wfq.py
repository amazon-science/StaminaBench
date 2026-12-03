"""Weighted fair queueing (WFQ) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# Sources A = 1.1.1.1 and B = 2.2.2.2; #1 and #2 have the same source but other destinations.
WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=200 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=1
    PACKET at=0 in=P2 src=2.2.2.2 dst=9.9.9.1 size=100 prio=3
    PACKET at=1 in=P2 src=2.2.2.2 dst=9.9.9.1 size=100 prio=2
    END at=6
"""
HEAD = [
    "0 ROUTE_SET 0.0.0.0/0 P1",
    "0 ARRIVE #1 P2 9.9.9.1 200", "0 ARRIVE #2 P2 9.9.9.2 100", "0 ARRIVE #3 P2 9.9.9.1 100",
    "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1",
]


def wfq_spec(weights, key, policy="WFQ", **features):
    return spec_of(fwd=4, policy=policy, features={**features, "wfq": {"weights": weights, "key": key}})


def sends(out):
    return [line for line in out if " SEND " in line]


def test_wfq_scaled_source():
    # Weights 1, 2, 4. Tick 0, virtual time 0: #1 = 0 + 200 × 2 = 400; #2 (source A, last tag 400) = 400 + 100 = 500;
    # #3 (source B) = 0 + 100 × 4 = 400. The tags 400 of #1 and #3 are equal: queue order, #1 (2 ticks); the virtual
    # time is 400. Tick 1: #4 (B, last tag 400) = max(400, 400) + 100 × 2 = 600. Tick 2: #3 (400), tick 3: #2 (500),
    # tick 4: #4 (600), so the virtual time ends at 600.
    out = run(wfq_spec("SCALED", "SOURCE"), WORKLOAD)
    assert out == HEAD + [
        "0 SEND P1 #1",
        "1 ARRIVE #4 P2 9.9.9.1 100", "1 FORWARD #4 P1",
        "2 SENT P1 #1", "2 SEND P1 #3",
        "3 SENT P1 #3", "3 SEND P1 #2",
        "4 SENT P1 #2", "4 SEND P1 #4",
        "5 SENT P1 #4",
        "END 6",
        "PACKET #1 SENT P2 P1 2 0 400", "PACKET #2 SENT P2 P1 4 3 500", "PACKET #3 SENT P2 P1 3 2 400",
        "PACKET #4 SENT P2 P1 5 3 600",
        "PORT P1 0 4 500 0 5 600", "PORT P2 4 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P1 4",
    ]


def test_wfq_scaled_flow():
    # FLOW: #2 (A to 9.9.9.2) is a new flow: 0 + 100 = 100, so it goes first at 0 and the virtual time is 100. #4 (B
    # to 9.9.9.1, last tag 400 of #3) = max(100, 400) + 200 = 600. Tick 1: #1 and #3 have 400, queue order: #1 (2
    # ticks). Tick 3: #3, tick 4: #4.
    out = run(wfq_spec("SCALED", "FLOW"), WORKLOAD)
    assert sends(out) == ["0 SEND P1 #2", "1 SEND P1 #1", "3 SEND P1 #3", "4 SEND P1 #4"]
    assert [line for line in out if line.startswith("PACKET")] == [
        "PACKET #1 SENT P2 P1 3 1 400", "PACKET #2 SENT P2 P1 1 0 100", "PACKET #3 SENT P2 P1 4 3 400",
        "PACKET #4 SENT P2 P1 5 3 600"]
    assert "PORT P1 0 4 500 0 5 600" in out


def test_wfq_equal_source():
    # Weights 1: #1 = 200, #2 = 200 + 100 = 300, #3 = 100: #3 first (1 tick), the virtual time is 100. Tick 1: #4 (B,
    # last tag 100) = 100 + 100 = 200; #1 (200) comes before #4 (200) in queue order: #1 (2 ticks), virtual time 200.
    # Tick 3: #4 (200), tick 4: #2 (300).
    out = run(wfq_spec("EQUAL", "SOURCE"), WORKLOAD)
    assert sends(out) == ["0 SEND P1 #3", "1 SEND P1 #1", "3 SEND P1 #4", "4 SEND P1 #2"]
    assert "PORT P1 0 4 500 0 5 300" in out


def test_wfq_tags_under_another_policy():
    # Under FIFO the tags and the virtual time follow the same rules: FIFO sends #1 (400) at 0, so the virtual time is
    # 400 when #4 enters at 1: max(400, 400) + 200 = 600. Then #2 (500) at 2, #3 (400) at 3, #4 at 4: the virtual time
    # goes down from 500 to 400 at 3, and ends at 600.
    out = run(wfq_spec("SCALED", "SOURCE", policy="FIFO"), WORKLOAD)
    assert sends(out) == ["0 SEND P1 #1", "2 SEND P1 #2", "3 SEND P1 #3", "4 SEND P1 #4"]
    assert [line.split()[-1] for line in out if line.startswith("PACKET")] == ["400", "500", "400", "600"]
    assert "PORT P1 0 4 500 0 5 600" in out


def test_wfq_refused_packet_has_no_tag():
    # Buffer 600. Tick 0: #1 (A, 500 bytes, priority 3) = 0 + 500 × 4 = 2000 is begun at once (5 ticks), the virtual
    # time is 2000. Tick 1: #2 (A, 500, priority 2) = max(2000, 2000) + 1000 = 3000 enters; #3 (B, 200) does not fit
    # the 100 bytes of room left: dropped FULL, it never entered a queue and has no tag; #4 (A, 100, priority 1) =
    # max(2000, 3000) + 100 = 3100 fits. At 5, #2 (3000) is begun, at 10 #4.
    spec = spec_of(fwd=4, buffer=600, policy="WFQ", features={"wfq": {"weights": "SCALED", "key": "SOURCE"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=500 prio=3
        PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.1 size=500 prio=2
        PACKET at=1 in=P2 src=2.2.2.2 dst=9.9.9.1 size=200 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=1
        END at=12
    """)
    assert sends(out) == ["0 SEND P1 #1", "5 SEND P1 #2", "10 SEND P1 #4"]
    assert [line for line in out if line.startswith("PACKET")] == [
        "PACKET #1 SENT P2 P1 5 0 2000", "PACKET #2 SENT P2 P1 10 4 3000", "PACKET #3 DROPPED P2 P1 1 0 -",
        "PACKET #4 SENT P2 P1 11 9 3100"]
    assert "PORT P1 0 3 1100 1 11 3100" in out


def test_wfq_smoke_and_witnesses():
    smoke(["wfq"])
    smoke(["wfq", "ttl", "linkdown", "aging", "preempt", "noise", "cutthrough", "mirror", "fragment", "tunnel"],
          n_specs=10, seed=1)
    found = witnessed_changes("wfq")
    assert found.get("add", 0) >= 8, found
    assert found.get("The last tags of weighted fair queueing are", 0) >= 6, found
    assert found.get("The weight of every priority in the tags of weighted fair queueing is", 0) + found.get(
        "The weights of the priorities 1, 2 and 3 in the tags of weighted fair queueing are", 0) >= 6, found
