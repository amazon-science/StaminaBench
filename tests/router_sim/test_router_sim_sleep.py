"""Sleeping ports on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=3 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    END at=7
"""


def sleep_spec(idle, wake, wake_on, buffer=600, **features):
    return spec_of(ports=2, buffer=buffer, fwd=4,
                   features={**features, "sleep": {"idle": idle, "wake": wake, "wake_on": wake_on}})


def test_queue_wake_1():
    # Both ports are IDLE with empty queues at the tally steps of 0 and 1: they fall asleep at 1, in port order. #1
    # arrives on the asleep P2 at 3 and waits as usual; it enters P1's queue, which wakes P1 after the FORWARD event.
    # Wake 1: P1 becomes IDLE at the start of the sending step of 4 and sends #1; idle at the tally steps of 5 and 6,
    # it falls asleep again at 6.
    out = run(sleep_spec(2, 1, "QUEUE"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "1 SLEEP P1", "1 SLEEP P2",
        "3 ARRIVE #1 P2 10.0.0.1 100", "3 FORWARD #1 P1", "3 WAKE P1",
        "4 SEND P1 #1", "5 SENT P1 #1", "6 SLEEP P1",
        "END 7",
        "PACKET #1 SENT P2 P1 5 1",
        "PORT P1 0 1 100 0 1 2", "PORT P2 1 0 0 0 0 1",
        "ROUTE 10.0.0.0/8 P1 1",
    ]


def test_route_wake_2():
    # ROUTE: P1 wakes as soon as the route of #1 is found, before the FORWARD event. Wake 2: IDLE at the sending step
    # of 5; #1 waits at the tally steps of 3 and 4, and P1 is idle only at the tally step of 6.
    out = run(sleep_spec(2, 2, "ROUTE"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "1 SLEEP P1", "1 SLEEP P2",
        "3 ARRIVE #1 P2 10.0.0.1 100", "3 WAKE P1", "3 FORWARD #1 P1",
        "5 SEND P1 #1", "6 SENT P1 #1",
        "END 7",
        "PACKET #1 SENT P2 P1 6 2",
        "PORT P1 0 1 100 0 1 1", "PORT P2 1 0 0 0 0 1",
        "ROUTE 10.0.0.0/8 P1 1",
    ]


def test_dropped_packet_wakes_only_on_route():
    # Idle 3: asleep at 2. #1 (700) is larger than the buffer (600), so it is dropped FULL. ROUTE: P1 wakes anyway
    # (IDLE at 5, asleep again at 7 after the tally steps of 5, 6, 7); QUEUE: P1 sleeps on.
    workload = WORKLOAD.replace("size=100", "size=700").replace("END at=7", "END at=8")
    out = run(sleep_spec(3, 2, "ROUTE"), workload)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "2 SLEEP P1", "2 SLEEP P2",
        "3 ARRIVE #1 P2 10.0.0.1 700", "3 WAKE P1", "3 DROP #1 FULL", "7 SLEEP P1",
        "END 8",
        "PACKET #1 DROPPED P2 P1 3 0",
        "PORT P1 0 0 0 1 0 2", "PORT P2 1 0 0 0 0 1",
        "ROUTE 10.0.0.0/8 P1 1",
    ]
    out = run(sleep_spec(3, 2, "QUEUE"), workload)
    assert out[:6] == ["0 ROUTE_SET 10.0.0.0/8 P1", "2 SLEEP P1", "2 SLEEP P2", "3 ARRIVE #1 P2 10.0.0.1 700",
                       "3 DROP #1 FULL", "END 8"]


def test_linkdown_on_asleep_port():
    # P1 is asleep from 1; the DOWN at 2 takes it down. #1, routed to the DOWN port (KEEP), is queued and does not
    # wake it. The UP at 4 makes P1 IDLE, and it sends #1 at once; asleep again at 6. P2 sleeps from 1 to the end.
    spec = sleep_spec(2, 1, "QUEUE", linkdown={"queue": "KEEP", "routes": "KEEP"})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        DOWN at=2 port=P1
        PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        UP at=4 port=P1
        END at=7
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "1 SLEEP P1", "1 SLEEP P2",
        "2 LINK_DOWN P1", "2 ARRIVE #1 P2 10.0.0.1 100", "2 FORWARD #1 P1",
        "4 LINK_UP P1", "4 SEND P1 #1", "5 SENT P1 #1", "6 SLEEP P1",
        "END 7",
        "PACKET #1 SENT P2 P1 5 2",
        "PORT P1 0 1 100 0 1 2 2", "PORT P2 1 0 0 0 0 0 1",
        "ROUTE 10.0.0.0/8 P1 1",
    ]


def test_paused_port_sleeps_before_aging():
    # P1 is paused (ALL) and holds #1, so its idle count stays 0. At the tally step of 1, P2 falls asleep, and then
    # aging (limit 2) drops #1; P1 counts as idle only from the tally step of 2 and falls asleep at 3, while paused.
    spec = sleep_spec(2, 1, "QUEUE", pause={"prios": "ALL", "again": "EXTEND"},
                      aging={"limit": 2, "scope": "QUEUED"})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PAUSE at=0 port=P1 ticks=9
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 PAUSED P1 9", "0 ARRIVE #1 P2 10.0.0.1 100", "0 FORWARD #1 P1",
        "1 SLEEP P2", "1 DROP #1 AGED", "3 SLEEP P1",
        "END 5",
        "PACKET #1 DROPPED P2 P1 1 2",
        "PORT P1 0 0 0 1 0 5 1 1", "PORT P2 1 0 0 0 0 0 1 0",
        "ROUTE 10.0.0.0/8 P1 1",
    ]


def test_sleep_smoke_and_witnesses():
    smoke(["sleep"])
    smoke(["sleep", "shaper", "pause", "preempt", "linkdown", "aging"], n_specs=8, seed=1)
    found = witnessed_changes("sleep")
    assert found.get("add", 0) >= 8, found
    assert found.get("A sleeping port", 0) >= 7, found
    assert found.get("A port", 0) >= 7, found
    assert found.get("A waking port", 0) >= 7, found
