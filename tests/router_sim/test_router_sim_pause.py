"""Pause frames on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PAUSE at=0 port=P1 ticks=3
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=1
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
    PAUSE at=1 port=P1 ticks=1
    PAUSE at=1 port=P3 ticks=2
    END at=6
"""
HEAD = ["0 ROUTE_SET 10.0.0.0/8 P1", "0 PAUSED P1 3", "0 ARRIVE #1 P2 10.0.0.1 100", "0 FORWARD #1 P1"]


def pause_spec(prios, again, **features):
    return spec_of(ports=2, fwd=4, features={**features, "pause": {"prios": prios, "again": again}})


def test_all_extend():
    # P1 is paused at 0 until 3. The PAUSE at 1 asks for 1 + 1 = 2: EXTEND keeps the later end, 3. P3 is lacking.
    # ALL: nothing is sent at 0, 1 and 2; FIFO sends #1 at 3 and #2 at 4. Paused at the tally steps of 0, 1, 2.
    out = run(pause_spec("ALL", "EXTEND"), WORKLOAD)
    assert out == HEAD + [
        "1 ARRIVE #2 P2 10.0.0.2 100", "1 PAUSED P1 3", "1 PAUSE_FAILED P3", "1 FORWARD #2 P1",
        "3 SEND P1 #1", "4 SENT P1 #1", "4 SEND P1 #2", "5 SENT P1 #2",
        "END 6",
        "PACKET #1 SENT P2 P1 4 3", "PACKET #2 SENT P2 P1 5 3",
        "PORT P1 0 2 200 0 2 3", "PORT P2 2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_all_reset():
    # RESET: the PAUSE at 1 makes the end 2, earlier than 3, so P1 sends #1 at 2 and #2 at 3. Paused at 0 and 1.
    out = run(pause_spec("ALL", "RESET"), WORKLOAD)
    assert out == HEAD + [
        "1 ARRIVE #2 P2 10.0.0.2 100", "1 PAUSED P1 2", "1 PAUSE_FAILED P3", "1 FORWARD #2 P1",
        "2 SEND P1 #1", "3 SENT P1 #1", "3 SEND P1 #2", "4 SENT P1 #2",
        "END 6",
        "PACKET #1 SENT P2 P1 3 2", "PACKET #2 SENT P2 P1 4 2",
        "PORT P1 0 2 200 0 2 2", "PORT P2 2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_low():
    # LOW: the paused P1 may still send #1 (priority 1) at 0, but not #2 (priority 2) at 1 and 2: #2 waits until 3.
    out = run(pause_spec("LOW", "EXTEND"), WORKLOAD)
    assert out == HEAD + [
        "0 SEND P1 #1",
        "1 SENT P1 #1", "1 ARRIVE #2 P2 10.0.0.2 100", "1 PAUSED P1 3", "1 PAUSE_FAILED P3", "1 FORWARD #2 P1",
        "3 SEND P1 #2", "4 SENT P1 #2",
        "END 6",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 4 2",
        "PORT P1 0 2 200 0 2 3", "PORT P2 2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_linkdown_ends_pause():
    # The pause of P1 (end 5) ends at its LINK_DOWN at 1; the PAUSE at 2 fails, P1 being DOWN. After the UP at 3, P1
    # is not paused and sends #1 at once. Paused only at the tally step of 0; DOWN at those of 1 and 2.
    spec = pause_spec("ALL", "EXTEND", linkdown={"queue": "KEEP", "routes": "KEEP"})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PAUSE at=0 port=P1 ticks=5
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        DOWN at=1 port=P1
        PAUSE at=2 port=P1 ticks=2
        UP at=3 port=P1
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 PAUSED P1 5", "0 ARRIVE #1 P2 10.0.0.1 100", "0 FORWARD #1 P1",
        "1 LINK_DOWN P1", "2 PAUSE_FAILED P1", "3 LINK_UP P1", "3 SEND P1 #1", "4 SENT P1 #1",
        "END 5",
        "PACKET #1 SENT P2 P1 4 3",
        "PORT P1 0 1 100 0 1 2 1", "PORT P2 1 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1",
    ]


def test_pause_smoke_and_witnesses():
    smoke(["pause"])
    smoke(["pause", "shaper", "sleep", "linkdown"], n_specs=8, seed=1)
    found = witnessed_changes("pause")
    assert found.get("add", 0) >= 8, found
    assert found.get("A paused port", 0) >= 6, found
    assert found.get("A PAUSE command for a paused port", 0) >= 6, found
