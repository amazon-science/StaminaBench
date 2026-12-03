"""Timeline on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# 2 ports, fwd 2. At 0, #4 is dropped NOPORT, #1 and #2 enter P1 and P1 begins #1 (200 bytes, 2 ticks); #3 waits.
# At the tally steps: tick 0, #3 waiting, #2 queued, #1 sending; tick 1 (#3 entered P1, no ARRIVE, DROP or SENT
# event), #2 and #3 queued, #1 sending; tick 2 (SENT #1, SEND #2), #3 queued, #2 sending; tick 3 (SENT #2, SEND #3),
# #3 sending; tick 4 (SENT #3), nothing; tick 5, nothing and no event.
WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=200 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
    END at=6
"""


def ticks(when, unit, workload=WORKLOAD, **core):
    out = run(spec_of(ports=2, **core, features={"timeline": {"when": when, "unit": unit}}), workload)
    return [line for line in out if " TICK " in line or line.startswith("TIMELINE")]


def test_active():
    # Ticks 0, 2, 3 and 4 are active; tick 4 writes its counts though they are all 0. The peak 3 is first at 0.
    assert ticks("ACTIVE", "PACKETS") == ["0 TICK 1 1 1", "2 TICK 0 1 1", "3 TICK 0 0 1", "4 TICK 0 0 0",
                                          "TIMELINE 4 3 0"]
    assert ticks("ACTIVE", "BYTES") == ["0 TICK 100 100 200", "2 TICK 0 100 100", "3 TICK 0 0 100", "4 TICK 0 0 0",
                                        "TIMELINE 4 400 0"]


def test_change():
    # Every tally step from 0 to 4 changes a count; tick 5 keeps 0 0 0. Bytes at 0 and 1 both total 400: the peak
    # tick is the first.
    assert ticks("CHANGE", "PACKETS") == ["0 TICK 1 1 1", "1 TICK 0 2 1", "2 TICK 0 1 1", "3 TICK 0 0 1",
                                          "4 TICK 0 0 0", "TIMELINE 5 3 0"]
    assert ticks("CHANGE", "BYTES") == ["0 TICK 100 100 200", "1 TICK 0 200 200", "2 TICK 0 100 100",
                                        "3 TICK 0 0 100", "4 TICK 0 0 0", "TIMELINE 5 400 0"]


def test_event_place_and_send_first():
    # The TICK event is the last event of its tick. Sending first, P1 begins #1 at 1: at the tally step of tick 0,
    # #3 waits and #1 and #2 are queued.
    out = run(spec_of(ports=2, features={"timeline": {"when": "ACTIVE", "unit": "PACKETS"}}), WORKLOAD)
    assert out[:8] == ["0 ROUTE_SET 0.0.0.0/0 P1", "0 ARRIVE #1 P2 9.9.9.1 200", "0 ARRIVE #2 P2 9.9.9.2 100",
                       "0 ARRIVE #3 P2 9.9.9.3 100", "0 ARRIVE #4 P3 9.9.9.4 100", "0 DROP #4 NOPORT",
                       "0 FORWARD #1 P1", "0 FORWARD #2 P1"]
    assert out[8:10] == ["0 SEND P1 #1", "0 TICK 1 1 1"]
    assert ticks("ACTIVE", "PACKETS", send_first=True)[0] == "0 TICK 1 2 0"


def test_later_peak_and_none():
    # #1 alone at 0 (sending), nothing at 1 after SENT #1; #2 and #3 at 2: #3 queued, #2 sending, a peak of 2 at 2.
    workload = """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
        PACKET at=2 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
        PACKET at=2 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
        END at=5
    """
    assert ticks("ACTIVE", "PACKETS", workload) == ["0 TICK 0 0 1", "1 TICK 0 0 0", "2 TICK 0 1 1", "3 TICK 0 0 1",
                                                    "4 TICK 0 0 0", "TIMELINE 5 2 2"]
    # A run without packets writes no TICK event, under either rule.
    empty = "ROUTE at=0 net=0.0.0.0/0 port=P1\nEND at=3"
    assert ticks("ACTIVE", "BYTES", empty) == ["TIMELINE 0 0 -"]
    assert ticks("CHANGE", "PACKETS", empty) == ["TIMELINE 0 0 -"]


def test_after_aging():
    # fwd 1, aging ALL with limit 2: #2 enters P1 at 1, and #2 and #3 are dropped for their wait in the tally step of
    # tick 1, before the counting: the TICK event of tick 1 comes after their DROP events and counts only #1, which P1
    # is sending. Tick 2 has no event; at 3 P1 sends #1.
    workload = """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=300 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
        END at=4
    """
    feats = {"aging": {"limit": 2, "scope": "ALL"}, "timeline": {"when": "ACTIVE", "unit": "PACKETS"}}
    out = run(spec_of(fwd=1, features=feats), workload)
    assert out[4:7] == ["0 FORWARD #1 P1", "0 SEND P1 #1", "0 TICK 2 0 1"]
    assert out[7:11] == ["1 FORWARD #2 P1", "1 DROP #2 AGED", "1 DROP #3 AGED", "1 TICK 0 0 1"]
    assert out[11:13] == ["3 SENT P1 #1", "3 TICK 0 0 0"]
    assert out[-1] == "TIMELINE 3 3 0"


def test_timeline_smoke_and_witnesses():
    smoke(["timeline", "ttl", "linkdown", "aging", "arp", "local"], n_specs=10, n_workloads=10)
    found = witnessed_changes("timeline")
    assert found.get("add", 0) >= 9, found
    assert all(n >= 7 for n in found.values()) and len(found) == 3, found
