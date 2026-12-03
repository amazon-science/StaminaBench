"""Queue histogram on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# The workload of the latency tests: 2 ports, fwd 2. At the tally steps of ticks 0 to 5, P1 holds (queue; sending):
# 0: #2 300; #1 100. 1: #3 100; #2 300. 2 and 3: #3, #4 200; #2 300. 4: #4 100; #3 100. 5: none; #4 100.
# P2 never holds a packet: its 6 tally steps are all in band 0.
WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=300 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
    PACKET at=2 in=P1 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
    END at=6
"""


def qhist(unit, sending, width=200, features=None):
    feats = dict(features or {})
    feats["histogram"] = {"unit": unit, "width": width, "sending": sending}
    out = run(spec_of(ports=2, features=feats), WORKLOAD)
    return [line for line in out if line.startswith("QHIST")]


def test_packets():
    # EXCLUDE: loads 1, 1, 2, 2, 1, 0. INCLUDE: 2, 2, 3, 3, 2, 1.
    assert qhist("PACKETS", "EXCLUDE") == ["QHIST P1 1 3 2 0", "QHIST P2 6 0 0 0"]
    assert qhist("PACKETS", "INCLUDE") == ["QHIST P1 0 1 3 2", "QHIST P2 6 0 0 0"]


def test_bytes():
    # Width 200: bands 0, 1 to 200, 201 to 400, more than 400. EXCLUDE: 300, 100, 200, 200, 100, 0. INCLUDE: 400,
    # 400, 500, 500, 200, 100. Width 100 (bands 0, 1 to 100, 101 to 200, more than 200), INCLUDE: 400, 400, 500, 500
    # in band 3, 200 in band 2, 100 in band 1.
    assert qhist("BYTES", "EXCLUDE") == ["QHIST P1 1 4 1 0", "QHIST P2 6 0 0 0"]
    assert qhist("BYTES", "INCLUDE") == ["QHIST P1 0 2 2 2", "QHIST P2 6 0 0 0"]
    assert qhist("BYTES", "INCLUDE", width=100) == ["QHIST P1 0 1 1 4", "QHIST P2 6 0 0 0"]


def test_after_aging():
    # fwd 1, aging ALL with limit 2: P1 sends #1 from 0 to 3; #2 enters P1 at 1 and is dropped for its wait at the end
    # of the tally step of tick 1, before the loads are found, so the queue of P1 is empty at every tally step. With
    # INCLUDE, P1 is sending #1 at the tally steps of ticks 0, 1 and 2.
    workload = """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=300 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
        END at=4
    """
    aging = {"limit": 2, "scope": "ALL"}
    out = run(spec_of(fwd=1, features={"aging": aging, "histogram": {"unit": "PACKETS", "width": 100,
                                                                     "sending": "EXCLUDE"}}), workload)
    assert out[-3:] == ["QHIST P1 4 0 0 0", "QHIST P2 4 0 0 0", "QHIST P3 4 0 0 0"]
    out = run(spec_of(fwd=1, features={"aging": aging, "histogram": {"unit": "PACKETS", "width": 100,
                                                                     "sending": "INCLUDE"}}), workload)
    assert out[-3:] == ["QHIST P1 1 3 0 0", "QHIST P2 4 0 0 0", "QHIST P3 4 0 0 0"]


def test_down_port():
    # linkdown KEEP: P1 goes down at 1 while sending #1 (dropped DOWN); #2 stays queued, and #3 (routes KEEP) enters
    # the queue of the DOWN port at 2. INCLUDE: the loads of P1 at the tally steps are 2 at 0 (#2 queued, #1 being
    # sent), 1 at 1 (#2) and 2 at 2 and 3 (#2 and #3).
    workload = """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=200 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
        DOWN at=1 port=P1
        PACKET at=2 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
        END at=4
    """
    feats = {"linkdown": {"queue": "KEEP", "routes": "KEEP"},
             "histogram": {"unit": "PACKETS", "width": 100, "sending": "INCLUDE"}}
    out = run(spec_of(ports=2, features=feats), workload)
    assert "1 DROP #1 DOWN" in out and "2 FORWARD #3 P1" in out
    assert out[-2:] == ["QHIST P1 0 1 3 0", "QHIST P2 4 0 0 0"]


def test_histogram_smoke_and_witnesses():
    smoke(["histogram", "ttl", "linkdown", "aging"], n_specs=10, n_workloads=10)
    found = witnessed_changes("histogram")
    assert found.get("add", 0) >= 9, found
    assert found.get("The queue histogram", 0) >= 8 and found.get("The load of a port in the queue histogram", 0) >= 8
    assert found.get("The bands of the queue histogram are", 0) >= 3, found
