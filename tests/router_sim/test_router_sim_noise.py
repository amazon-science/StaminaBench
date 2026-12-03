"""Noisy links (noise) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

TWO_PACKETS = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    NOISE at=0 port=P1 ticks=2
    NOISE at=0 port=P4 ticks=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
    END at=6
"""


def test_noise_resend_once_then_error():
    # NOISE at 0 with ticks=2: the last noisy tick of P1 is 2, so the transmission steps of ticks 1 and 2 are noisy;
    # the router lacks P4. #1 (1 tick) begins at 0 and is lost at 1; it was never queued again, so it goes back with
    # its place (before #2) and P1 begins it again at 1. At 2 it is lost again: tries 1, so it is dropped ERROR, and
    # P1 begins #2 (2 ticks), which finishes at 4, after the noise: SENT. #1 was SENDING at every tally: wait 0.
    spec = spec_of(features={"noise": {"retry": "RESEND", "tries": 1, "place": "SAME"}})
    assert run(spec, TWO_PACKETS) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 NOISY P1 2", "0 NOISE_FAILED P4",
        "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.2 200", "0 FORWARD #1 P1", "0 FORWARD #2 P1",
        "0 SEND P1 #1",
        "1 LOST P1 #1", "1 SEND P1 #1",
        "2 LOST P1 #1", "2 DROP #1 ERROR", "2 SEND P1 #2",
        "4 SENT P1 #2",
        "END 6",
        "PACKET #1 DROPPED P2 P1 2 0", "PACKET #2 SENT P2 P1 4 2",
        "PORT P1 0 1 200 1 4 2", "PORT P2 2 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_noise_drop_at_once():
    # DROP: #1 is lost at 1 and dropped at once; #2 begins at 1 and finishes at 3, after the noise.
    spec = spec_of(features={"noise": {"retry": "DROP", "tries": 1, "place": "SAME"}})
    out = run(spec, TWO_PACKETS)
    assert out[8:12] == ["1 LOST P1 #1", "1 DROP #1 ERROR", "1 SEND P1 #2", "3 SENT P1 #2"]
    assert "PORT P1 0 1 200 1 3 1" in out


LAST_WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    NOISE at=0 port=P1 ticks=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
    NOISE at=1 port=P1 ticks=1
    NOISE at=1 port=P2 ticks=3
    END at=5
"""


def test_noise_last_place_and_extension():
    # The NOISE at 0 makes tick 1 noisy; the NOISE at 1 sets the last noisy tick to 1 + 1 = 2. #1 is lost at 1 and
    # gets the last place in queue order, after #2, so FIFO sends #2 at 1; #2 is lost at 2 (noisy) and goes last,
    # after #1. #1 is sent at 3, #2 at 4. Each was queued again once (tries 2). #1 waits in the tally of tick 1, #2 in
    # those of ticks 0 and 2.
    spec = spec_of(features={"noise": {"retry": "RESEND", "tries": 2, "place": "LAST"}})
    assert run(spec, LAST_WORKLOAD) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 NOISY P1 1",
        "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.2 100", "0 FORWARD #1 P1", "0 FORWARD #2 P1",
        "0 SEND P1 #1",
        "1 LOST P1 #1", "1 NOISY P1 2", "1 NOISY P2 4", "1 SEND P1 #2",
        "2 LOST P1 #2", "2 SEND P1 #1",
        "3 SENT P1 #1", "3 SEND P1 #2",
        "4 SENT P1 #2",
        "END 5",
        "PACKET #1 SENT P2 P1 3 1", "PACKET #2 SENT P2 P1 4 2",
        "PORT P1 0 2 200 0 4 2", "PORT P2 2 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_noise_same_place():
    # SAME: #1 keeps its place before #2, so P1 begins it again at 1. The NOISE at 1 made tick 2 noisy, so #1 is
    # lost again at 2 and queued again a second time (tries 2); it is sent at 3, then #2 at 4.
    spec = spec_of(features={"noise": {"retry": "RESEND", "tries": 2, "place": "SAME"}})
    out = run(spec, LAST_WORKLOAD)
    assert out[7:16] == ["1 LOST P1 #1", "1 NOISY P1 2", "1 NOISY P2 4", "1 SEND P1 #1",
                         "2 LOST P1 #1", "2 SEND P1 #1", "3 SENT P1 #1", "3 SEND P1 #2", "4 SENT P1 #2"]


def test_noise_lost_packet_needs_no_gap():
    # With gaps (1 tick, ALL): the lost #1 is not sent, so P1 is IDLE and begins #1 again at 1; after the SENT of #1
    # at 2 the port is GAP for tick 2, and begins #2 at 3.
    spec = spec_of(features={"noise": {"retry": "RESEND", "tries": 1, "place": "SAME"},
                             "gap": {"gap": 1, "small": "ALL"}})
    out = run(spec, LAST_WORKLOAD.replace("NOISE at=1 port=P1 ticks=1", "NOISE at=1 port=P3 ticks=1"))
    assert out[7:14] == ["1 LOST P1 #1", "1 NOISY P3 2", "1 NOISY P2 4", "1 SEND P1 #1", "2 SENT P1 #1",
                         "3 SEND P1 #2", "4 SENT P1 #2"]


def test_noise_smoke_and_witnesses():
    smoke(["noise"])
    smoke(["noise", "linkdown", "gap", "drain", "llq", "aging"], n_specs=10)
    found = witnessed_changes("noise")
    assert found.get("add", 0) >= 7, found
    assert found.get("A packet lost on a noisy link is", 0) >= 7, found
