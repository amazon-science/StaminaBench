"""Queue watermarks on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# The workload of the latency tests: 2 ports, fwd 2. FORWARD events of P1: #1 at 0 (queue 100), #2 at 0 (#1 and #2:
# 400), #3 at 1 (#1 was sent in the transmission step, #2 is still queued: 400), #4 at 2 (#2 is being sent: #3 and
# #4, 200). The queue of P1 at the tally steps of ticks 0 to 5: 300, 100, 200, 200, 100, and empty at 5.
WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=300 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
    PACKET at=2 in=P1 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
    END at=6
"""


def port_lines(at, ties, workload=WORKLOAD, **core):
    out = run(spec_of(ports=2, features={"watermark": {"at": at, "ties": ties}}, **core), workload)
    return [line for line in out if line.startswith("PORT")]


EVENTS = [
    "0 ROUTE_SET 0.0.0.0/0 P1", "0 ARRIVE #1 P2 9.9.9.1 100", "0 ARRIVE #2 P2 9.9.9.2 300",
    "0 ARRIVE #3 P2 9.9.9.3 100", "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1",
    "1 SENT P1 #1", "1 FORWARD #3 P1", "1 SEND P1 #2",
    "2 ARRIVE #4 P1 9.9.9.4 100", "2 FORWARD #4 P1",
    "4 SENT P1 #2", "4 SEND P1 #3",
    "5 SENT P1 #3", "5 SEND P1 #4",
    "END 6",
]


def events(at, ties):
    out = run(spec_of(ports=2, features={"watermark": {"at": at, "ties": ties}}), WORKLOAD)
    return out[:out.index("END 6") + 1]


def test_enter():
    # The first measure (100 at 0) and the second (400 at 0) are new peaks, each one with its PEAK event right after
    # the FORWARD event; 400 at 1 equals the peak and 200 at 2 is below it. The peak tick is 0 (FIRST) or 1 (LAST).
    # P2 was never measured.
    assert port_lines("ENTER", "FIRST") == ["PORT P1 1 3 500 0 6 400 0", "PORT P2 3 0 0 0 0 - -"]
    assert port_lines("ENTER", "LAST") == ["PORT P1 1 3 500 0 6 400 1", "PORT P2 3 0 0 0 0 - -"]
    expected = list(EVENTS)
    expected.insert(5, "0 PEAK P1 100")
    expected.insert(7, "0 PEAK P1 400")
    assert events("ENTER", "LAST") == expected


def test_tally():
    # The peak 300 at the tally step of tick 0 only: its PEAK event comes at the end of tick 0. The queue is empty at
    # the tally step of tick 5, which gives no measure.
    assert port_lines("TALLY", "FIRST") == ["PORT P1 1 3 500 0 6 300 0", "PORT P2 3 0 0 0 0 - -"]
    assert port_lines("TALLY", "LAST") == ["PORT P1 1 3 500 0 6 300 0", "PORT P2 3 0 0 0 0 - -"]
    expected = list(EVENTS)
    expected.insert(7, "0 PEAK P1 300")
    assert events("TALLY", "FIRST") == expected


def test_two_ports():
    # fwd 4: #1 and #2 enter P2, #3 and #4 enter P1 at 0; P1 begins #3 and P2 begins #1, both sent at 1. TALLY: at the
    # end of tick 0 the queues hold #4 (P1, 300) and #2 (P2, 200), measured in port order. ENTER: each FORWARD event
    # makes a new peak of its port.
    workload = """
        ROUTE at=0 net=10.0.0.0/8 port=P2
        ROUTE at=0 net=20.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.2 size=300 prio=2
        END at=3
    """
    head = ["0 ROUTE_SET 10.0.0.0/8 P2", "0 ROUTE_SET 20.0.0.0/8 P1", "0 ARRIVE #1 P3 10.0.0.1 100",
            "0 ARRIVE #2 P3 10.0.0.2 200", "0 ARRIVE #3 P3 20.0.0.1 100", "0 ARRIVE #4 P3 20.0.0.2 300"]
    tail = ["1 SENT P1 #3", "1 SENT P2 #1", "1 SEND P1 #4", "1 SEND P2 #2", "END 3"]
    out = run(spec_of(fwd=4, features={"watermark": {"at": "TALLY", "ties": "FIRST"}}), workload)
    assert out[:out.index("END 3") + 1] == head + [
        "0 FORWARD #1 P2", "0 FORWARD #2 P2", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 SEND P1 #3", "0 SEND P2 #1",
        "0 PEAK P1 300", "0 PEAK P2 200"] + tail
    # Each port sent one packet by the end at 3 (#4 and #2 are still SENDING).
    assert out[-5:-3] == ["PORT P1 0 1 100 0 3 300 0", "PORT P2 0 1 100 0 3 200 0"]
    out = run(spec_of(fwd=4, features={"watermark": {"at": "ENTER", "ties": "FIRST"}}), workload)
    assert out[:out.index("END 3") + 1] == head + [
        "0 FORWARD #1 P2", "0 PEAK P2 100", "0 FORWARD #2 P2", "0 PEAK P2 300", "0 FORWARD #3 P1", "0 PEAK P1 100",
        "0 FORWARD #4 P1", "0 PEAK P1 400", "0 SEND P1 #3", "0 SEND P2 #1"] + tail


def test_tally_ties():
    # #1 (300) and #2 (200) enter P1 at 0: measures 300 and 500 at 0. P1 sends #1 from 0 to 3 and #2 from 3 to 5: at
    # the tally steps of ticks 0, 1 and 2 its queue holds #2 (200), and then nothing.
    workload = """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=300 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=200 prio=2
        END at=6
    """
    assert port_lines("TALLY", "FIRST", workload)[0] == "PORT P1 0 2 500 0 5 200 0"
    assert port_lines("TALLY", "LAST", workload)[0] == "PORT P1 0 2 500 0 5 200 2"
    assert port_lines("ENTER", "LAST", workload)[0] == "PORT P1 0 2 500 0 5 500 0"


def test_send_first():
    # #1 (300), #2 and #3 (100 each) at 0, fwd 3. Sending first: P1 sends nothing at 0, so its queue holds 500 bytes
    # at the tally step of tick 0; it sends #1 from 1 to 4, and the queue holds 200 at the tally steps of 1 to 3 and
    # 100 at 4. Forwarding first: P1 begins #1 at 0 (sent at 3), the queue holds 200 at 0, 1 and 2, then 100 at 3 and
    # nothing at 4.
    workload = """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=300 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
        END at=5
    """
    assert port_lines("TALLY", "LAST", workload, fwd=3, send_first=True)[0] == "PORT P1 0 1 300 0 4 500 0"
    assert port_lines("TALLY", "LAST", workload, fwd=3)[0] == "PORT P1 0 2 400 0 5 200 2"
    # ENTER: the third FORWARD event at 0 measures 500 either way.
    assert port_lines("ENTER", "LAST", workload, fwd=3)[0] == "PORT P1 0 2 400 0 5 500 0"


def test_aging_first():
    # fwd 1, aging ALL with limit 2: P1 sends #1 from 0 to 3; #2 enters P1 at 1 (a measure of 100 with ENTER) and is
    # dropped for its wait at the end of the tally step of tick 1, with #3, before the queues are measured. With
    # TALLY the queue of P1 is empty at every measure, so it is never measured. The aged field of P1 is 1 (#2).
    workload = """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=300 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
        END at=4
    """
    feats = {"aging": {"limit": 2, "scope": "ALL"}, "watermark": {"at": "TALLY", "ties": "LAST"}}
    out = run(spec_of(fwd=1, features=feats), workload)
    assert out[6:9] == ["1 FORWARD #2 P1", "1 DROP #2 AGED", "1 DROP #3 AGED"]
    assert "PORT P1 0 1 300 1 3 1 - -" in out
    feats["watermark"]["at"] = "ENTER"
    out = run(spec_of(fwd=1, features=feats), workload)
    assert "PORT P1 0 1 300 1 3 1 300 0" in out


def test_watermark_smoke_and_witnesses():
    smoke(["watermark", "ttl", "linkdown", "aging"], n_specs=10, n_workloads=10)
    found = witnessed_changes("watermark")
    assert found.get("add", 0) >= 9, found
    assert all(n >= 7 for n in found.values()) and len(found) == 3, found
