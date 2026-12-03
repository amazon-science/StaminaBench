"""Cut-through on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_cutthrough_extra_send_first():
    # The sending step comes first, so the queues are empty when it runs at 0. In the forwarding step #1 enters the
    # empty queue of the idle P1 and cuts through with 1 + 1 ticks: sent at 2. #2 finds P1 BUSY; #3 (300) is too
    # large (200) and waits for the sending step of 1, which gives it 3 ticks. #2 is begun in the sending step of 2
    # without the extra tick.
    spec = spec_of(fwd=3, send_first=True, features={"cutthrough": {"extra": 1, "size": 200, "prios": "ALL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=300 prio=2
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2",
        "0 ARRIVE #1 P3 10.0.0.1 100", "0 ARRIVE #2 P3 10.0.0.2 100", "0 ARRIVE #3 P3 20.0.0.1 300",
        "0 FORWARD #1 P1", "0 SEND P1 #1", "0 FORWARD #2 P1", "0 FORWARD #3 P2",
        "1 SEND P2 #3",
        "2 SENT P1 #1", "2 SEND P1 #2",
        "3 SENT P1 #2",
        "4 SENT P2 #3",
        "END 6",
        "PACKET #1 SENT P3 P1 2 0", "PACKET #2 SENT P3 P1 3 2", "PACKET #3 SENT P3 P2 4 1",
        "PORT P1 0 2 200 0 3 1", "PORT P2 0 1 300 0 3 0", "PORT P3 3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2", "ROUTE 20.0.0.0/8 P2 1",
    ]


def test_cutthrough_urgent_with_mirror():
    # URGENT: #1 (priority 1) cuts through at P1 in the forwarding step; mirror SEND copies it right after that SEND,
    # and the copy #3 (SAME: priority 1) enters the empty queue of the idle P2 in the forwarding step, so it cuts
    # through too. #2 (priority 2) finds P1 BUSY. At 2 P1 begins #2 in the sending step; its copy #4 enters the queue
    # of P2, which the sending step reaches next: P2 sends it in the same step, which is no cut-through.
    spec = spec_of(features={"mirror": {"when": "SEND", "prio": "SAME"},
                             "cutthrough": {"extra": 0, "size": 300, "prios": "URGENT"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        MIRROR at=0 from=P1 to=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=200 prio=1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 MIRROR_SET P1 P2",
        "0 ARRIVE #1 P3 10.0.0.1 200", "0 ARRIVE #2 P3 10.0.0.2 100",
        "0 FORWARD #1 P1", "0 SEND P1 #1", "0 COPY #3 #1", "0 FORWARD #3 P2", "0 SEND P2 #3", "0 FORWARD #2 P1",
        "2 SENT P1 #1", "2 SENT P2 #3", "2 SEND P1 #2", "2 COPY #4 #2", "2 FORWARD #4 P2", "2 SEND P2 #4",
        "3 SENT P1 #2", "3 SENT P2 #4",
        "END 5",
        "PACKET #1 SENT P3 P1 2 0", "PACKET #2 SENT P3 P1 3 2", "PACKET #3 SENT P3 P2 2 0",
        "PACKET #4 SENT P3 P2 3 0",
        "PORT P1 0 2 300 0 3 2 1", "PORT P2 0 2 300 0 3 0 1", "PORT P3 2 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_cutthrough_wrapped_size():
    # The tunnels wrap first: #1 grows to 220, more than 200, and waits for the sending step (3 ticks); #2 grows to
    # 140 and cuts through at P2 (2 ticks). The ARRIVE events show the sizes before wrapping.
    spec = spec_of(features={"tunnel": {"max": 500, "over": "DROP"},
                             "cutthrough": {"extra": 0, "size": 200, "prios": "ALL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 tunnel=40
        ROUTE at=0 net=20.0.0.0/8 port=P2 tunnel=40
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=180 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2",
        "0 ARRIVE #1 P3 10.0.0.1 180", "0 ARRIVE #2 P3 20.0.0.1 100",
        "0 WRAP #1 220", "0 FORWARD #1 P1", "0 WRAP #2 140", "0 FORWARD #2 P2", "0 SEND P2 #2", "0 SEND P1 #1",
        "2 SENT P2 #2", "3 SENT P1 #1",
        "END 5",
        "PACKET #1 SENT P3 P1 3 0 220", "PACKET #2 SENT P3 P2 2 0 140",
        "PORT P1 0 1 220 0 3 0", "PORT P2 0 1 140 0 2 1", "PORT P3 2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1 40 1", "ROUTE 20.0.0.0/8 P2 1 40 1",
    ]


def test_cutthrough_smoke_and_witnesses():
    smoke(["cutthrough", "ttl", "linkdown", "aging", "mirror", "multicast", "fragment", "tunnel"], n_specs=12)
    found = witnessed_changes("cutthrough")
    assert found.get("add", 0) >= 8, found
    assert found.get("A packet that cuts through", 0) >= 8, found
    assert sum(n for key, n in found.items() if key.startswith("Packets of up to")) >= 7, found
    prios = found.get("Only packets of priority 1", 0) + found.get("Packets of every priority", 0)
    assert prios >= 7, found
