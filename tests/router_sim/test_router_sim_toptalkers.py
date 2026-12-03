"""Top talkers on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# 2 ports, fwd 4, buffer 600. #1, #2 and #3 (200, 100, 300 bytes) enter P1 at 0 and #4 (100) at 1; #5 arrives on P3,
# which the router lacks, and is dropped NOPORT. P1 sends #1 (0 to 2), #2 (2 to 3), #3 (3 to 6) and #4 (6 to 7).
# Sent: 1.1.1.1 200 (1), 2.2.2.2 200 (#2, #4), 3.3.3.3 300 (1), all 700; to 9.9.9.1 300 (#1, #2), to 9.9.9.2 400
# (#3, #4). Arrived: the same and 4.4.4.4 (to 9.9.9.3) 500, all 1200.
WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=200 prio=2
    PACKET at=0 in=P2 src=2.2.2.2 dst=9.9.9.1 size=100 prio=2
    PACKET at=0 in=P2 src=3.3.3.3 dst=9.9.9.2 size=300 prio=2
    PACKET at=1 in=P2 src=2.2.2.2 dst=9.9.9.2 size=100 prio=2
    PACKET at=1 in=P3 src=4.4.4.4 dst=9.9.9.3 size=500 prio=2
    END at=10
"""


def tops(count, key, top, workload=WORKLOAD):
    out = run(spec_of(ports=2, fwd=4, features={"toptalkers": {"count": count, "key": key, "top": top}}), workload)
    return [line for line in out if line.startswith("TOP ")]


def test_sent_source():
    # 1.1.1.1 and 2.2.2.2 tie at 200: the smaller address first. Shares: 30000 // 700 = 42, 20000 // 700 = 28.
    assert tops("SENT", "SOURCE", 2) == ["TOP 3.3.3.3 300 1 42", "TOP 1.1.1.1 200 1 28"]
    assert tops("SENT", "SOURCE", 4) == ["TOP 3.3.3.3 300 1 42", "TOP 1.1.1.1 200 1 28", "TOP 2.2.2.2 200 2 28"]


def test_arrived_source():
    # #5 arrived though it was dropped right after its ARRIVE event. Shares of 1200: 41, 25, 16.
    assert tops("ARRIVED", "SOURCE", 3) == ["TOP 4.4.4.4 500 1 41", "TOP 3.3.3.3 300 1 25", "TOP 1.1.1.1 200 1 16"]


def test_destination():
    assert tops("SENT", "DESTINATION", 3) == ["TOP 9.9.9.2 400 2 57", "TOP 9.9.9.1 300 2 42"]
    assert tops("ARRIVED", "DESTINATION", 2) == ["TOP 9.9.9.3 500 1 41", "TOP 9.9.9.2 400 2 33"]


def test_none_and_end():
    # The END at 4 comes before P1 sends #3 and #4: only #1 and #2 count as sent. A run without packets has no line.
    workload = WORKLOAD.replace("END at=10", "END at=4")
    assert tops("SENT", "SOURCE", 3, workload) == ["TOP 1.1.1.1 200 1 66", "TOP 2.2.2.2 100 1 33"]
    assert tops("ARRIVED", "SOURCE", 3, "ROUTE at=0 net=0.0.0.0/0 port=P1\nEND at=3") == []


def test_toptalkers_smoke_and_witnesses():
    smoke(["toptalkers", "ttl", "linkdown", "aging", "tunnel", "fragment", "mirror"], n_specs=10, n_workloads=10)
    found = witnessed_changes("toptalkers")
    assert found.get("add", 0) >= 9, found
    assert found.get("The top talkers", 0) >= 18, found  # count and key, both in every spec
