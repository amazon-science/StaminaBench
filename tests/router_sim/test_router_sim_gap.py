"""Inter-packet gaps (gap) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

THREE_PACKETS = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
    END at=8
"""


def test_gap_exempt():
    # #1 (200 bytes, 2 ticks) is sent at 2: more than 100 bytes, so P1 is GAP and its gap ends at 2 + 2 = 4; it is
    # GAP in the tallies of ticks 2 and 3 and begins #2 at 4. #2 and #3 have 100 bytes: no gap after them.
    spec = spec_of(fwd=3, features={"gap": {"gap": 2, "small": "EXEMPT"}})
    assert run(spec, THREE_PACKETS) == [
        "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P2 10.0.0.1 200", "0 ARRIVE #2 P2 10.0.0.2 100", "0 ARRIVE #3 P2 10.0.0.3 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 SEND P1 #1",
        "2 SENT P1 #1",
        "4 SEND P1 #2",
        "5 SENT P1 #2", "5 SEND P1 #3",
        "6 SENT P1 #3",
        "END 8",
        "PACKET #1 SENT P2 P1 2 0", "PACKET #2 SENT P2 P1 5 4", "PACKET #3 SENT P2 P1 6 5",
        "PORT P1 0 3 400 0 4 2", "PORT P2 3 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_gap_all_with_linkdown():
    # ALL, 1 tick: after every SENT P1 is GAP for one tally. #2 is sent at 3, so its gap would end at 4, but the DOWN
    # at 3 makes the GAP port DOWN (no packet to drop, KEEP keeps #3); at 4 the gap end finds it DOWN and leaves it,
    # and the UP at 4 makes it IDLE, so it begins #3 at 4. Gap ticks: tallies of 1 and 5; down: tally of 3.
    spec = spec_of(fwd=3, features={"linkdown": {"queue": "KEEP", "routes": "KEEP"},
                                    "gap": {"gap": 1, "small": "ALL"}})
    workload = THREE_PACKETS.replace("size=200", "size=100").replace(
        "    END at=8", "    DOWN at=3 port=P1\n    UP at=4 port=P1\n    END at=8")
    assert run(spec, workload) == [
        "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.2 100", "0 ARRIVE #3 P2 10.0.0.3 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 SEND P1 #1",
        "1 SENT P1 #1",
        "2 SEND P1 #2",
        "3 SENT P1 #2", "3 LINK_DOWN P1",
        "4 LINK_UP P1", "4 SEND P1 #3",
        "5 SENT P1 #3",
        "END 8",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 3 2", "PACKET #3 SENT P2 P1 5 4",
        "PORT P1 0 3 300 0 3 1 2", "PORT P2 3 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_gap_send_first():
    # Sending comes first, so #1 (2 ticks) is begun at 1 and sent at 3; its gap (1 tick) ends at the start of tick 4,
    # and #2 is begun in the sending step of 4. #2 has 100 bytes: P1 begins #3 right after the SENT of #2 at 5.
    spec = spec_of(fwd=3, send_first=True, features={"gap": {"gap": 1, "small": "EXEMPT"}})
    out = run(spec, THREE_PACKETS)
    assert out[7:12] == ["1 SEND P1 #1", "3 SENT P1 #1", "4 SEND P1 #2", "5 SENT P1 #2", "5 SEND P1 #3"]


def test_gap_smoke_and_witnesses():
    smoke(["gap"])
    smoke(["gap", "linkdown", "noise", "drain"], n_specs=10)
    found = witnessed_changes("gap")
    assert found.get("add", 0) >= 7, found
    assert found.get("Packets of 100 bytes or less", 0) >= 7, found
