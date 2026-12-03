"""Longest queue (HEAVIEST) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=3
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=200 prio=3
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.4 size=200 prio=2
    END at=8
"""
HEAD = [
    "0 ROUTE_SET 0.0.0.0/0 P1",
    "0 ARRIVE #1 P2 9.9.9.1 100", "0 ARRIVE #2 P2 9.9.9.2 100", "0 ARRIVE #3 P2 9.9.9.3 200",
    "0 ARRIVE #4 P2 9.9.9.4 200",
    "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1",
]


def longest_spec(count, tie, **core):
    return spec_of(fwd=4, policy="HEAVIEST", features={"longest": {"count": count, "tie": tie}}, **core)


def sends(out):
    return [line for line in out if " SEND " in line]


def test_longest_bytes_high():
    # The queue fills to 600 bytes, exactly the buffer. Tick 0: the loads of the priorities 1, 2 and 3 are 100, 200
    # and 300, so priority 3 first, its first packet in queue order, #2 (1 tick). Tick 1: loads 100, 200, 200; of the
    # equal loads of 2 and 3 the higher priority, 2: #4 (2 ticks). Tick 3: loads 100, 0, 200: #3 (2 ticks). Tick 5:
    # #1, sent at 6.
    out = run(longest_spec("BYTES", "HIGH"), WORKLOAD)
    assert out == HEAD + [
        "0 SEND P1 #2",
        "1 SENT P1 #2", "1 SEND P1 #4",
        "3 SENT P1 #4", "3 SEND P1 #3",
        "5 SENT P1 #3", "5 SEND P1 #1",
        "6 SENT P1 #1",
        "END 8",
        "PACKET #1 SENT P2 P1 6 5", "PACKET #2 SENT P2 P1 1 0", "PACKET #3 SENT P2 P1 5 3",
        "PACKET #4 SENT P2 P1 3 1",
        "PORT P1 0 4 600 0 6", "PORT P2 4 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P1 4",
    ]


def test_longest_bytes_low():
    # LOW: at tick 1 the equal loads 200 of priorities 2 and 3 go to the lower priority, 3: #3 (2 ticks). Tick 3:
    # loads 100, 200, 0: #4 (2 ticks), then #1 at 5.
    out = run(longest_spec("BYTES", "LOW"), WORKLOAD)
    assert sends(out) == ["0 SEND P1 #2", "1 SEND P1 #3", "3 SEND P1 #4", "5 SEND P1 #1"]


def test_longest_packets_high():
    # PACKETS: tick 0 loads 1, 1, 2: #2. Tick 1: loads 1, 1, 1, all equal: HIGH takes priority 1, #1 (1 tick). Tick
    # 2: loads 0, 1, 1: priority 2, #4 (2 ticks). Tick 4: #3, sent at 6.
    out = run(longest_spec("PACKETS", "HIGH"), WORKLOAD)
    assert sends(out) == ["0 SEND P1 #2", "1 SEND P1 #1", "2 SEND P1 #4", "4 SEND P1 #3"]
    assert "PACKET #1 SENT P2 P1 2 1" in out


def test_longest_packets_low():
    # PACKETS, LOW: tick 1 loads 1, 1, 1: priority 3, #3 (2 ticks). Tick 3: loads 1, 1, 0: the lower of 1 and 2 is 2,
    # #4 (2 ticks). Tick 5: #1.
    out = run(longest_spec("PACKETS", "LOW"), WORKLOAD)
    assert sends(out) == ["0 SEND P1 #2", "1 SEND P1 #3", "3 SEND P1 #4", "5 SEND P1 #1"]


def test_longest_loads_count_only_packets_within_the_credit():
    # Shaping with SKIP, a credit of at most 500 that grows by 25. Tick 0: #1 alone, credit 500 -> 300. Tick 1: #2 to
    # #5 enter while P1 sends. Tick 2: credit 350; #2 (400 bytes) is larger, so the loads count only #3 (priority 2,
    # 100) and #4, #5 (priority 3, 200 + 100): priority 3 first, #4, credit 150. Counting #2 too would have put
    # priority 2 first. Tick 4: credit 200, loads 100 and 100, the higher priority 2: #3, credit 100. Tick 5: credit
    # 125: #5, credit 25. Ticks 6, 7, 8: credit 50, 75, 100, smaller than #2: the port is held three times.
    spec = spec_of(fwd=4, buffer=1200, policy="HEAVIEST", features={
        "shaper": {"burst": 500, "fill": 25, "skip": "SKIP"}, "longest": {"count": "BYTES", "tie": "HIGH"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=200 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.2 size=400 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.4 size=200 prio=3
        PACKET at=1 in=P2 src=1.1.1.1 dst=9.9.9.5 size=100 prio=3
        END at=9
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 ARRIVE #1 P2 9.9.9.1 200", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 ARRIVE #2 P2 9.9.9.2 400", "1 ARRIVE #3 P2 9.9.9.3 100", "1 ARRIVE #4 P2 9.9.9.4 200",
        "1 ARRIVE #5 P2 9.9.9.5 100",
        "1 FORWARD #2 P1", "1 FORWARD #3 P1", "1 FORWARD #4 P1", "1 FORWARD #5 P1",
        "2 SENT P1 #1", "2 SEND P1 #4",
        "4 SENT P1 #4", "4 SEND P1 #3",
        "5 SENT P1 #3", "5 SEND P1 #5",
        "6 SENT P1 #5",
        "END 9",
        "PACKET #1 SENT P2 P1 2 0", "PACKET #2 QUEUED P2 P1 - 8", "PACKET #3 SENT P2 P1 5 3",
        "PACKET #4 SENT P2 P1 4 1", "PACKET #5 SENT P2 P1 6 4",
        "PORT P1 0 4 600 0 6 100 3", "PORT P2 5 0 0 0 0 500 0", "PORT P3 0 0 0 0 0 500 0",
        "ROUTE 0.0.0.0/0 P1 5",
    ]


def test_longest_smoke_and_witnesses():
    smoke(["longest"])
    smoke(["longest", "ttl", "linkdown", "aging", "shaper", "pause", "llq", "preempt"], n_specs=10, seed=1)
    found = witnessed_changes("longest")
    assert found.get("add", 0) >= 8, found
    assert found.get("Under `HEAVIEST`, the load of a priority is", 0) >= 6, found
    assert found.get("Under `HEAVIEST`, of priorities with equal loads the lower priority", 0) + found.get(
        "Under `HEAVIEST`, of priorities with equal loads the higher priority", 0) >= 6, found
