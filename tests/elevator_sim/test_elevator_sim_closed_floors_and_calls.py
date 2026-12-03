"""Closed floors and the calls they touch, on hand-derived workloads: calls that go off at a CLOSEFLOOR or a GOTO lose
their cars at once, riders going to transfer or couriers who are rerouted, the call log, Batching and the passengers of
a call with closed floors, SERVED after WRONGWAY, Lockout with Transfers, refused passengers and closing doors, and a
QUAKE on an open car whose rider is at its destination."""

from elevator_sim_helpers import run, spec_of

CLOSE = {"floorclose": {"waiting": "LEAVE", "riders": "LOBBY"}}


def test_a_call_that_goes_off_at_closefloor_loses_its_car_at_once():
    # vev's call (0, UP) goes to A at tick 0, and A opens at the lobby with the direction UP. At tick 1 floor 3
    # closes: vev no longer counts, so (0, UP) goes off and loses A at once, at the CLOSEFLOOR command. gon then puts
    # the call on again, assigned to no car, so the assignment step of tick 1 assigns it again: A, the nearest.
    spec = spec_of(starts=(0, 7), features=CLOSE)
    out = run(spec, """
        CALL at=0 name=vev from=0 to=3
        CLOSEFLOOR at=1 floor=3
        CALL at=1 name=gon from=0 to=4
        OPENFLOOR at=9 floor=3
    """)
    assert out[:8] == [
        "0 CALL vev 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CLOSEFLOOR 3", "1 CALL gon 0 UP", "1 ASSIGN 0 UP A", "1 BOARD gon A", "1 CLOSE A 0",
    ]


def test_a_call_that_goes_off_at_a_goto_to_a_closed_floor_loses_its_car_at_once():
    # Redirect KEEP. pip's call (0, UP) goes to A at tick 0, which departs down from 4. At tick 1 the GOTO keeps pip
    # in its place (the direction stays UP), but floor 5 is closed: pip no longer counts, and (0, UP) goes off and
    # loses A at once, at the GOTO command. qua puts it on again, so the assignment step of tick 1 assigns it: A, at
    # floor 3, is nearer than B at 7.
    spec = spec_of(starts=(4, 7), features={"redirect": {"same": "KEEP"}, **CLOSE})
    out = run(spec, """
        CLOSEFLOOR at=0 floor=5
        CALL at=0 name=pip from=0 to=2
        GOTO at=1 name=pip to=5
        CALL at=1 name=qua from=0 to=3
        OPENFLOOR at=8 floor=5
    """)
    assert out[:7] == [
        "0 CLOSEFLOOR 5", "0 CALL pip 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 4 DOWN",
        "1 GOTO pip 5", "1 CALL qua 0 UP", "1 ASSIGN 0 UP A",
    ]


TRANSFER_CLOSE = {"transfers": {"trips": "ALL", "board": "ANY"}, **CLOSE}


def test_a_rider_going_to_transfer_rerouted_to_its_onward_floor_arrives_there():
    # cof (7 to 0) is going to transfer: its destination is the sky lobby 4, its onward floor 0. The sky lobby closes
    # at tick 2 and cof is rerouted to the lobby, its onward floor, so it is no longer going to transfer. A passes the
    # closed floor 4 and opens at the lobby at tick 8 (no work beyond, no call: NONE): cof alights and is DONE, with no
    # TRANSFER.
    spec = spec_of(starts=(7, 0), features=TRANSFER_CLOSE)
    out = run(spec, """
        CALL at=0 name=cof from=7 to=0
        CLOSEFLOOR at=2 floor=4
    """)
    assert out[:12] == [
        "0 CALL cof 7 DOWN", "0 ASSIGN 7 DOWN A", "0 OPEN A 7 DOWN",
        "1 BOARD cof A", "1 CLOSE A 7", "1 DEPART A 7 DOWN",
        "2 CLOSEFLOOR 4", "2 REROUTE cof 0",
        "8 OPEN A 0 NONE", "8 ALIGHT cof A", "8 CLOSE A 0", "END 9",
    ]
    # wait 1 (tick 0), ride 7 (ticks 1 to 7), no TRANSFER event.
    assert "PASSENGER cof DONE 8 1 7 0" in out


def test_a_rider_going_to_transfer_rerouted_elsewhere_transfers_at_its_new_destination():
    # del (6 to 1) is going to transfer at the sky lobby 4, onward floor 1. The sky lobby closes at tick 2 and del is
    # rerouted to the lobby, which is not its onward floor: it stays going to transfer. A opens at the lobby at tick
    # 7: del alights and transfers there, and begins to wait at the lobby for floor 1 (the trip 0 to 1 does not cross
    # the sky lobby). Its call goes to A, open there, which takes the direction UP of del and boards it.
    spec = spec_of(starts=(6, 7), features=TRANSFER_CLOSE)
    out = run(spec, """
        CALL at=0 name=del from=6 to=1
        CLOSEFLOOR at=2 floor=4
    """)
    assert out[:18] == [
        "0 CALL del 6 DOWN", "0 ASSIGN 6 DOWN A", "0 OPEN A 6 DOWN",
        "1 BOARD del A", "1 CLOSE A 6", "1 DEPART A 6 DOWN",
        "2 CLOSEFLOOR 4", "2 REROUTE del 0",
        "7 OPEN A 0 NONE", "7 ALIGHT del A", "7 TRANSFER del", "7 CALL del 0 UP", "7 ASSIGN 0 UP A",
        "7 BOARD del A", "7 CLOSE A 0", "7 DEPART A 0 UP",
        "8 OPEN A 1 NONE", "8 ALIGHT del A",
    ]
    # wait 1 (tick 0), ride 7 (ticks 1 to 7), one TRANSFER.
    assert "PASSENGER del DONE 8 1 7 1" in out


def test_a_courier_rerouted_to_its_final_destination_ends_its_trip_there():
    # gif (1 via 3 to 0) rides A toward its via floor. Floor 3 closes at tick 2 and the reroute gives the first leg
    # the lobby, its final destination. A halts at the closed floor 3 (no work beyond it upward), departs down, and
    # opens at the lobby at tick 6: gif finishes its first leg there and its trip ends: DONE, no PAUSED, 1 leg.
    spec = spec_of(starts=(1, 7), features={"couriers": {"resume": "PAUSE", "pause": 3}, **CLOSE})
    out = run(spec, """
        CALL at=0 name=gif from=1 to=0 via=3
        CLOSEFLOOR at=2 floor=3
    """)
    assert out[:12] == [
        "0 CALL gif 1 UP", "0 ASSIGN 1 UP A", "0 OPEN A 1 UP",
        "1 BOARD gif A", "1 CLOSE A 1", "1 DEPART A 1 UP",
        "2 CLOSEFLOOR 3", "2 REROUTE gif 0",
        "3 HALT A 3", "3 DEPART A 3 DOWN",
        "6 OPEN A 0 NONE", "6 ALIGHT gif A",
    ]
    assert "PASSENGER gif DONE 6 1 5 1" in out


def test_callog_last_a_call_that_comes_on_as_a_floor_opens_keeps_the_tick_it_went_on():
    # Call log LAST. x puts (0, UP) on at tick 0 (on 1, c = 0). Floor 3 closes at tick 1: x no longer counts, the
    # call goes off and loses A; y, bound for the closed floor, puts no call on. Floor 3 opens at tick 3: the call
    # comes on again, which is not a going on for the call log, and goes to A, halted at 5. A opens at the lobby at
    # tick 8, x and y board, and the BOARD of y makes the call go off: SERVED with ticks 8 - 0 = 8.
    spec = spec_of(starts=(7, 7), features={**CLOSE, "callog": {"at": "LAST"}})
    out = run(spec, """
        CALL at=0 name=x from=0 to=3
        CLOSEFLOOR at=1 floor=3
        CALL at=1 name=y from=0 to=3
        OPENFLOOR at=3 floor=3
    """)
    assert out[:13] == [
        "0 CALL x 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 7 DOWN",
        "1 CLOSEFLOOR 3", "1 CALL y 0 UP",
        "2 HALT A 5",
        "3 OPENFLOOR 3", "3 ASSIGN 0 UP A", "3 DEPART A 5 DOWN",
        "8 OPEN A 0 UP", "8 BOARD x A", "8 BOARD y A", "8 SERVED 0 UP A 8",
    ]
    assert out[-2:] == ["CALLOG UP 1 1 8 8", "CALLOG DOWN 0 0 0 0"]


def test_callog_first_a_call_that_comes_on_as_a_floor_opens_is_not_served_again():
    # Call log FIRST. Floor 3 is closed: y (bound for 3) puts no call on, x puts (0, UP) on at tick 0. A opens at the
    # lobby, x boards at tick 1: SERVED 1 - 0 = 1, and the call goes off (y does not count). Floor 3 opens at tick 2:
    # the call comes on again without going on, and A gets it; A opens at the lobby again in the motion step of tick
    # 5 and y boards in that doors step, with no SERVED, as x boarded since the call last went on.
    spec = spec_of(starts=(0, 7), features={**CLOSE, "callog": {"at": "FIRST"}})
    out = run(spec, """
        CLOSEFLOOR at=0 floor=3
        CALL at=0 name=y from=0 to=3
        CALL at=0 name=x from=0 to=2
        OPENFLOOR at=2 floor=3
    """)
    assert out[:19] == [
        "0 CLOSEFLOOR 3", "0 CALL y 0 UP", "0 CALL x 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD x A", "1 SERVED 0 UP A 1", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 OPENFLOOR 3", "2 ASSIGN 0 UP A",
        "3 OPEN A 2 DOWN", "3 ALIGHT x A", "3 CLOSE A 2", "3 DEPART A 2 DOWN",
        "5 OPEN A 0 UP", "5 BOARD y A", "5 CLOSE A 0", "5 DEPART A 0 UP",
    ]
    assert out[-2:] == ["CALLOG UP 1 1 1 1", "CALLOG DOWN 0 0 0 0"]


def test_the_head_count_leaves_out_the_passengers_who_do_not_count():
    # LIGHT, head count PEOPLE. Floor 5 is closed, so n (2 to 5) does not count. At tick 0 (2, UP) goes to A (equal
    # head counts 0, A nearer) and (6, UP) goes to B (A's head count is 1: m only). At tick 1 the head counts of A
    # (m) and B (j) are both 1, and A, at floor 1, is nearer to k's call than B, at 6: A gets (1, DOWN).
    spec = spec_of(starts=(0, 7), policy="LIGHT", features={**CLOSE, "lightest": {"count": "PEOPLE"}})
    out = run(spec, """
        CLOSEFLOOR at=0 floor=5
        CALL at=0 name=n from=2 to=5
        CALL at=0 name=m from=2 to=3
        CALL at=0 name=j from=6 to=7
        CALL at=1 name=k from=1 to=0
    """)
    assert out[:11] == [
        "0 CLOSEFLOOR 5", "0 CALL n 2 UP", "0 CALL m 2 UP", "0 CALL j 6 UP",
        "0 ASSIGN 2 UP A", "0 ASSIGN 6 UP B", "0 DEPART A 0 UP", "0 DEPART B 7 DOWN",
        "1 OPEN B 6 UP", "1 CALL k 1 DOWN", "1 ASSIGN 1 DOWN A",
    ]


def test_the_express_car_looks_only_at_the_passengers_who_count():
    # Express A serves the lobby and the odd floors. Floor 3 is closed, so n (1 to 3) is not a passenger of the call
    # (1, UP); its only passenger is m, bound for 2, which A does not serve. So A cannot take the call, although it
    # stands at floor 1, and B gets it.
    spec = spec_of(starts=(1, 7), features={**CLOSE, "express": {"car": "A", "serves": "ODD", "low": 5}})
    out = run(spec, """
        CLOSEFLOOR at=0 floor=3
        CALL at=0 name=n from=1 to=3
        CALL at=0 name=m from=1 to=2
        OPENFLOOR at=12 floor=3
    """)
    assert out[:5] == ["0 CLOSEFLOOR 3", "0 CALL n 1 UP", "0 CALL m 1 UP", "0 ASSIGN 1 UP B", "0 DEPART B 7 DOWN"]


def test_a_passenger_going_to_transfer_is_refused_only_at_the_sky_lobby():
    # Lockout TOP, BOTH. rob (0 to 7) has no badge, but it is going to transfer: its destination is the sky lobby 4,
    # so it is not refused at the lobby. It transfers at 4 at tick 5 and begins to wait for floor 7: refused there.
    spec = spec_of(starts=(0, 7), features={"transfers": {"trips": "ALL", "board": "ANY"},
                                            "lockout": {"floors": "TOP", "check": "BOTH"}})
    out = run(spec, "CALL at=0 name=rob from=0 to=7")
    assert out[:11] == [
        "0 CALL rob 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD rob A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "5 OPEN A 4 NONE", "5 ALIGHT rob A", "5 TRANSFER rob", "5 CALL rob 4 UP", "5 DENIED rob",
    ]


def test_a_refused_passenger_does_not_make_a_closing_car_reopen():
    # Doortime opening 1, closing 2, reopen ON. A opens for x at 7 (OPENING at tick 0, OPEN at tick 1), x boards at
    # tick 2 and A begins to close. At tick 3, y (no badge) begins to wait at the secured floor 7 while A is CLOSING
    # there with the direction DOWN, y's direction: y is refused right after its CALL event, before the rule of
    # Doortime looks at it, so A does not reopen and closes at tick 4.
    spec = spec_of(starts=(7, 0), features={"lockout": {"floors": "TOP", "check": "BOTH"},
                                            "doortime": {"opening": 1, "closing": 2, "reopen": "ON"}})
    out = run(spec, """
        CALL at=0 name=x from=7 to=6 badge=1
        CALL at=3 name=y from=7 to=5
    """)
    assert out[:10] == [
        "0 CALL x 7 DOWN", "0 ASSIGN 7 DOWN A", "0 OPENING A 7",
        "1 OPEN A 7 DOWN",
        "2 BOARD x A", "2 CLOSING A 7",
        "3 CALL y 7 DOWN", "3 DENIED y",
        "4 CLOSE A 7", "4 DEPART A 7 DOWN",
    ]


def test_at_a_quake_a_rider_at_its_destination_escapes():
    # Earthquake LEAVE. gaf boards A at the lobby at tick 1 (2 open ticks, 1 left). A breaks down at tick 2 with its
    # door open, floor 2 closes and gaf is rerouted to the lobby, but no rider alights from a broken car. A is repaired
    # at tick 5, OPEN again, and the QUAKE of tick 5 makes every rider of an OPEN car leave the car and the building,
    # also gaf, whose destination is the floor of the car: ESCAPE, LEFT. A then closes with its last open tick.
    spec = spec_of(starts=(0, 0), dwell=2, features={"breakdowns": {"calls": "KEEP"},
                                                     "earthquake": {"riders": "LEAVE", "calls": "DROP"}, **CLOSE})
    out = run(spec, """
        CALL at=0 name=gaf from=0 to=2
        BREAK at=2 car=A ticks=3
        CLOSEFLOOR at=2 floor=2
        QUAKE at=5 ticks=2
    """)
    assert out[:11] == [
        "0 CALL gaf 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD gaf A",
        "2 BROKEN A", "2 CLOSEFLOOR 2", "2 REROUTE gaf 0",
        "5 REPAIRED A", "5 QUAKE 7", "5 ESCAPE gaf A", "5 CLOSE A 0",
    ]
    assert out[11] == "END 6"
    assert any(line.startswith("PASSENGER gaf LEFT 5 1 4") for line in out)


def test_batching_new_a_call_that_comes_on_as_a_floor_opens_has_lost_its_car():
    # Batching period 2, NEW. x's call (0, UP) goes to A at tick 0, a batch tick. Floor 3 closes at tick 1: the call
    # goes off and loses A at once. It comes on again when floor 3 opens at tick 3, which is not a going on, so it has
    # been assigned since it last went on: it lost its car, and the assignment step of tick 3, not a batch tick,
    # assigns it: A, halted at 5, is nearer than B.
    spec = spec_of(starts=(7, 7), features={**CLOSE, "batching": {"period": 2, "mode": "NEW"}})
    out = run(spec, """
        CALL at=0 name=x from=0 to=3
        CLOSEFLOOR at=1 floor=3
        OPENFLOOR at=3 floor=3
    """)
    assert out[:8] == [
        "0 CALL x 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 7 DOWN",
        "1 CLOSEFLOOR 3",
        "2 HALT A 5",
        "3 OPENFLOOR 3", "3 ASSIGN 0 UP A", "3 DEPART A 5 DOWN",
    ]


def test_callog_a_call_that_comes_on_at_a_goto_keeps_the_tick_it_went_on():
    # Call log LAST, Redirect KEEP. x puts (0, UP) on at tick 0 (on 1, c = 0). Floor 3 closes at tick 1: x no longer
    # counts, and the call goes off and loses A. At tick 2 the GOTO gives x the open floor 2, in the same direction:
    # x keeps its place and counts again, so the call comes on without a CALL event, which is not a going on. A,
    # halted at 5, gets it, passes the closed floor 3 and opens at the lobby at tick 7: x boards, SERVED 7 - 0 = 7.
    spec = spec_of(starts=(7, 7), features={"redirect": {"same": "KEEP"}, **CLOSE, "callog": {"at": "LAST"}})
    out = run(spec, """
        CALL at=0 name=x from=0 to=3
        CLOSEFLOOR at=1 floor=3
        GOTO at=2 name=x to=2
        OPENFLOOR at=9 floor=3
    """)
    assert out[:11] == [
        "0 CALL x 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 7 DOWN",
        "1 CLOSEFLOOR 3",
        "2 HALT A 5", "2 GOTO x 2", "2 ASSIGN 0 UP A", "2 DEPART A 5 DOWN",
        "7 OPEN A 0 UP", "7 BOARD x A", "7 SERVED 0 UP A 7",
    ]
    assert out[-2:] == ["CALLOG UP 1 1 7 7", "CALLOG DOWN 0 0 0 0"]


def test_callog_served_comes_after_wrongway():
    # Call log LAST, Wrong way ALWAYS. a and b board A at the lobby at tick 1; b's BOARD makes (0, UP) go off: SERVED
    # 1 - 0. w's call (3, DOWN) goes to A, at floor 2, at tick 3. A opens at 3 for a with the direction UP (b is bound
    # for 6), no passenger waits there in that direction, and w boards the wrong way: BOARD, WRONGWAY, and then the
    # SERVED of its call, which goes off: 4 - 3 = 1.
    spec = spec_of(starts=(0, 7), features={"wrongway": {"mode": "ALWAYS", "after": 6}, "callog": {"at": "LAST"}})
    out = run(spec, """
        CALL at=0 name=a from=0 to=3
        CALL at=0 name=b from=0 to=6
        CALL at=3 name=w from=3 to=1
    """)
    assert out[:17] == [
        "0 CALL a 0 UP", "0 CALL b 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD a A", "1 BOARD b A", "1 SERVED 0 UP A 1", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 CALL w 3 DOWN", "3 ASSIGN 3 DOWN A",
        "4 OPEN A 3 UP", "4 ALIGHT a A", "4 BOARD w A", "4 WRONGWAY w A", "4 SERVED 3 DOWN A 1", "4 CLOSE A 3",
    ]
