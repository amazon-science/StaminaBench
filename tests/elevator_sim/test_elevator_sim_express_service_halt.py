"""The forced stop of Service for an express car that halts at a floor that it does not serve and goes out of service
there."""

from elevator_sim_helpers import run, spec_of


def test_forced_stop_ends_when_an_express_car_goes_out_at_a_halt():
    # The express car A (even floors and the lobby) gets SERVICE (NOW) at tick 2 while it moves toward 3, which it does
    # not serve: it halts there and goes out. When it comes back it is no longer going out of service, so it has no
    # forced stop: it passes floor 4 and opens at 6 for its call 6 DOWN, taking the direction of that call; it does not
    # open at 4 with NONE.
    spec = spec_of(floors=9, starts=(5, 0, 0), capacity=4, dwell=3, policy="ROUND", ties="IDLE", features={
        "service": {"mode": "NOW"}, "weights": {"default": 60, "limit": 240, "mode": "SKIP"},
        "accel": {"extra": 1, "mode": "BOTH"}, "express": {"car": "A", "low": 6, "serves": "EVEN"},
        "zones": {"mode": "STRICT", "order": "DOWN"}, "speeds": {"car": "LAST", "heavy": 2, "mode": "LOADED"},
        "energy": {"budget": 10, "hold": "ALL", "scope": "GROUP", "start": 3, "window": 5}})
    out = run(spec, """
        CALL name=vig kg=110 to=4 at=0 from=0
        SERVICE at=2 car=A ticks=8
        CALL at=4 name=sut from=6 to=0 kg=110
        CALL at=7 to=1 name=wiw from=0
        CALL name=ker at=10 kg=60 to=0 from=4
        CALL at=17 name=vug from=1 to=0
    """)
    assert "13 OPEN A 4 NONE" not in out
    assert "16 OPEN A 6 DOWN" in out
