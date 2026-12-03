"""Blocked jobs and moves on hand-checked workloads: the machine that a blocked job holds in Buffers, the wakeup order
of a wait for a move that began as a wait for a vehicle in Transport, moves that take time without a transfer, the
buffer check before the outsourcing check and held jobs in Outsourcing, held jobs that are launched in Hold, and the
extra tick of Alternates with lot sizes. The last two tests check that the workloads in focus of outsourcing and
gridlock show those events often. Each expected output is derived from the texts of the sections named in the
comments."""

import random

import pytest

from staminabench.benchmarks.factory_sim.engine import run_workload
from staminabench.benchmarks.factory_sim.sampling import sample_initial_spec
from staminabench.benchmarks.factory_sim.sessions import generate_workload
from factory_sim_helpers import run, spec_of, with_features

BUFFERS = {"caps": [1, 1], "order": "FIFO"}

# A1 is held by a blocked job from tick 1 to tick 4: aa ends its operation on A1 at 1 and is blocked for B, because
# cc, which a RELEASE command blocked at 0, is blocked for B before it (Buffers). At 1 cc is unblocked and fills the
# queue of B, so aa is unblocked only at 4, when cc has left the queue of B (it starts at 3) and ended (at 4).
HELD_A1 = """
    RELEASE at=0 name=aa prio=1 route=A1,B1
    RELEASE at=0 name=bb prio=1 route=B3
    RELEASE at=0 name=cc prio=1 route=B1
"""
HELD_A1_EVENTS = [
    "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb B", "0 RELEASE cc", "0 BLOCKED cc B",
    "0 START aa A1", "0 START bb B1",
    "1 FINISH aa A1", "1 BLOCKED aa B", "1 UNBLOCKED cc", "1 QUEUE cc B",
]
HELD_A1_END = [
    "3 FINISH bb B1", "3 DONE bb", "3 START cc B1",
    "4 FINISH cc B1", "4 DONE cc", "4 UNBLOCKED aa", "4 QUEUE aa B", "4 START aa B1",
    "5 FINISH aa B1", "5 DONE aa",
    "END 5", "JOB aa DONE 5 2 0 3", "JOB bb DONE 3 3 0 0", "JOB cc DONE 4 1 2 1", "MACHINE A1 1 1", "MACHINE B1 5 3",
]


@pytest.mark.parametrize("cards,count", [(1, "QUEUE"), (2, "ALL")])
def test_machine_held_by_a_blocked_job_holds_no_job_for_the_kanban_limit(cards, count):
    spec = spec_of(stations=(1, 1), features={"buffers": BUFFERS, "kanban": {"cards": cards, "count": count}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A2
        RELEASE at=0 name=bb prio=1 route=B2,A1
        RELEASE at=1 name=dd prio=1 route=A1,B1
        RELEASE at=1 name=cc prio=1 route=B1
    """)
    # At 2 aa ends on A1, and bb ends on B1 and is blocked for A, whose queue holds dd: bb holds B1. dd, next
    # operation at B, can start on A1: B1 holds no job (Buffers: every other rule takes it as a machine that holds no
    # job), so the kanban limit lets dd start although the queue of B holds cc. B1 does not count as idle, so cc
    # waits. At 3 dd ends and is blocked for B (cc fills it), holding A1; A has room, so bb is unblocked and enters
    # the queue of A, and cc starts on B1. At 4 cc has ended, dd is unblocked, and bb and dd start.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb B", "0 START aa A1", "0 START bb B1",
        "1 RELEASE dd", "1 QUEUE dd A", "1 RELEASE cc", "1 QUEUE cc B",
        "2 FINISH aa A1", "2 DONE aa", "2 FINISH bb B1", "2 BLOCKED bb A", "2 START dd A1",
        "3 FINISH dd A1", "3 BLOCKED dd B", "3 UNBLOCKED bb", "3 QUEUE bb A", "3 START cc B1",
        "4 FINISH cc B1", "4 DONE cc", "4 UNBLOCKED dd", "4 QUEUE dd B", "4 START bb A1", "4 START dd B1",
        "5 FINISH bb A1", "5 DONE bb", "5 FINISH dd B1", "5 DONE dd",
        "END 5", "JOB aa DONE 2 2 0 0", "JOB bb DONE 5 3 1 1", "JOB dd DONE 5 2 1 1", "JOB cc DONE 4 1 2 0",
        "MACHINE A1 4 3", "MACHINE B1 4 3", "BUFFER A 1 0", "BUFFER B 1 0",
    ]


def test_machine_held_by_a_blocked_job_draws_no_power():
    spec = spec_of(stations=(1, 1), features={"buffers": BUFFERS,
                                              "energy": {"limit": 2, "release": "NOW", "setup_draws": True}})
    out = run(spec, HELD_A1)
    # At the end of the dispatch steps, A1 and B1 draw power at 0 (aa, bb), only B1 at 1 to 3 (A1 is held by the
    # blocked aa, which holds no job, so A1 draws no power), and only B1 at 4 (aa starts on B1). So 2 machines draw
    # power at the end of one dispatch step: ENERGY 2 1.
    assert out == HELD_A1_EVENTS + HELD_A1_END + ["BUFFER A 0 0", "BUFFER B 2 0", "ENERGY 2 1"]


def test_machine_held_by_a_blocked_job_draws_power_only_in_the_tick_of_the_finish():
    spec = spec_of(stations=(1, 1), features={"buffers": BUFFERS,
                                              "energy": {"limit": 2, "release": "TICK", "setup_draws": True}})
    out = run(spec, HELD_A1)
    # With TICK, A1 draws power until the end of tick 1, in which aa left it with its FINISH event, so 2 machines
    # draw power at 0 and 1. At 4 aa stops holding A1, which is not a job leaving it: A1 draws no power then, and only
    # B1 does. ENERGY 2 2.
    assert out == HELD_A1_EVENTS + HELD_A1_END + ["BUFFER A 0 0", "BUFFER B 2 0", "ENERGY 2 2"]


@pytest.mark.parametrize("mode", ["HEAD", "STAY"])
def test_recall_and_down_find_no_job_on_a_machine_held_by_a_blocked_job(mode):
    spec = spec_of(stations=(1, 1), features={"recall": {"to": "HEAD", "rest": True}, "breakdowns": {"mode": mode},
                                              "buffers": BUFFERS})
    out = run(spec, HELD_A1 + """
        RECALL at=2 machine=A1
        DOWN at=2 machine=A1
        UP at=3 machine=A1
    """)
    # At 2 A1 holds no job: the RECALL command fails, and the DOWN command breaks A1 down with no job to move, so aa
    # keeps holding it. The UP command at 3 comes after the completion step. A1 is down in the run step of tick 2 only.
    end = HELD_A1_END[:2] + ["3 UP A1"] + HELD_A1_END[2:]
    assert out == HELD_A1_EVENTS + ["2 RECALL_FAILED A1", "2 DOWN A1"] + end + [
        "DOWNTIME A1 1 1", "DOWNTIME B1 0 0", "BUFFER A 0 0", "BUFFER B 2 0"]


def test_machine_held_by_a_blocked_job_begins_a_maintenance():
    spec = spec_of(stations=(1, 1), features={"maintenance": {"every": 3, "ticks": 1, "clear": False},
                                              "buffers": {"caps": [3, 1], "order": "FIFO"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A1
        RELEASE at=0 name=bb prio=1 route=A1
        RELEASE at=0 name=cc prio=1 route=A1,B1
        RELEASE at=0 name=dd prio=1 route=B9
        RELEASE at=0 name=ee prio=1 route=B1
    """)
    # ee is blocked for B at 0 (dd fills it) and unblocked at 1. cc, the third start on A1, ends at 3 and is blocked
    # for B, whose queue holds ee, so cc holds A1. A1 holds no job and is due, so it begins a maintenance in that
    # dispatch step, before the unblocking, and the maintenance ends at 4. cc is unblocked at 10, when ee has left the
    # queue of B and ended. B1 has 3 starts at the end, but the run ends before another dispatch step.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 RELEASE cc", "0 QUEUE cc A",
        "0 RELEASE dd", "0 QUEUE dd B", "0 RELEASE ee", "0 BLOCKED ee B", "0 START aa A1", "0 START dd B1",
        "1 FINISH aa A1", "1 DONE aa", "1 UNBLOCKED ee", "1 QUEUE ee B", "1 START bb A1",
        "2 FINISH bb A1", "2 DONE bb", "2 START cc A1",
        "3 FINISH cc A1", "3 BLOCKED cc B", "3 MAINT_START A1",
        "4 MAINT_END A1",
        "9 FINISH dd B1", "9 DONE dd", "9 START ee B1",
        "10 FINISH ee B1", "10 DONE ee", "10 UNBLOCKED cc", "10 QUEUE cc B", "10 START cc B1",
        "11 FINISH cc B1", "11 DONE cc",
        "END 11", "JOB aa DONE 1 1 0 0", "JOB bb DONE 2 1 1 0", "JOB cc DONE 11 2 2 7", "JOB dd DONE 9 9 0 0",
        "JOB ee DONE 10 1 8 1", "MACHINE A1 3 3", "MACHINE B1 11 3",
        "MAINTENANCE A1 0 1", "MAINTENANCE B1 3 0", "BUFFER A 0 0", "BUFFER B 2 0",
    ]


def test_wait_for_a_move_after_a_vehicle_wait_wakes_in_the_order_of_its_move_event():
    spec = spec_of(stations=(1, 1), wake_first=True,
                   features={"transport": {"vehicles": 1, "ticks": 1, "back": False}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A1,B1
        RELEASE at=0 name=bb prio=1 route=A1,B1
        RELEASE at=0 name=cc prio=1 route=B2,W1,B1
    """)
    # At 2, in the completion step, bb waits for the vehicle (aa rides it until 2) and then cc begins its cure, which
    # ends at 3. In the vehicle step of 2 bb takes the vehicle: its wait for the move ends at 3, and it began at its
    # WAIT bb MOVE event (Transport), after the cure of cc. So at 3 cc wakes first, and it enters the queue of B before
    # bb, and starts before it.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 RELEASE cc", "0 QUEUE cc B",
        "0 START aa A1", "0 START cc B1",
        "1 FINISH aa A1", "1 LOAD aa 1", "1 WAIT aa MOVE", "1 START bb A1",
        "2 FINISH bb A1", "2 WAIT bb VEHICLE", "2 FINISH cc B1", "2 WAIT cc CURE", "2 WAKE aa", "2 QUEUE aa B",
        "2 LOAD bb 1", "2 WAIT bb MOVE", "2 START aa B1",
        "3 FINISH aa B1", "3 DONE aa", "3 WAKE cc", "3 QUEUE cc B", "3 WAKE bb", "3 QUEUE bb B", "3 START cc B1",
        "4 FINISH cc B1", "4 DONE cc", "4 START bb B1",
        "5 FINISH bb B1", "5 DONE bb",
        "END 5", "JOB aa DONE 3 2 0", "JOB bb DONE 5 2 2", "JOB cc DONE 4 3 0", "MACHINE A1 2 2", "MACHINE B1 5 4",
        "VEHICLE 1 2",
    ]


def test_outsourced_first_operation_counts_as_started_for_a_vehicle():
    spec = spec_of(stations=(1, 1), transfer=0, features={
        "transport": {"vehicles": 1, "ticks": 1, "back": False},
        "outsourcing": {"limit": 2, "extra": 1, "pick": "ARRIVING"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A5
        RELEASE at=0 name=bb prio=1 route=A5
        RELEASE at=0 name=xx prio=1 route=A1,B1
    """)
    # xx finds 2 jobs in the queue of A and is outsourced: its wait ends at 0 + 1 + 1. Its outsourced operation counts
    # as an operation it started at A (Outsourcing), so its move to B needs a vehicle, although the transfer is 0;
    # B is checked when that move ends, at 3.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 RELEASE xx", "0 OUTSOURCE xx A",
        "0 WAIT xx OUTSOURCED", "0 START aa A1",
        "2 WAKE xx", "2 LOAD xx 1", "2 WAIT xx MOVE",
        "3 WAKE xx", "3 QUEUE xx B", "3 START xx B1",
        "4 FINISH xx B1", "4 DONE xx",
        "5 FINISH aa A1", "5 DONE aa", "5 START bb A1",
        "10 FINISH bb A1", "10 DONE bb",
        "END 10", "JOB aa DONE 5 5 0 0", "JOB bb DONE 10 5 5 0", "JOB xx DONE 4 1 0 1", "MACHINE A1 10 2",
        "MACHINE B1 1 1", "VEHICLE 1 1",
    ]


def test_a_blocked_job_is_checked_for_outsourcing_only_when_it_is_unblocked():
    spec = spec_of(stations=(1, 1), features={"buffers": {"caps": [2, 2], "order": "FIFO"},
                                              "outsourcing": {"limit": 2, "extra": 1, "pick": "ARRIVING"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A1,A1,A1
        RELEASE at=0 name=bb prio=1 route=A3
        RELEASE at=1 name=cc prio=1 route=A1
    """)
    # At 1 aa moves to A, the station of the operation it started last: no buffer check, and the queue holds only bb,
    # so it enters. Then cc finds 2 jobs counting toward A, the capacity: it is blocked, and it is not checked for
    # outsourcing, although the queue holds 2 jobs. At 2 it is unblocked, and the queue holds only aa then.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 START aa A1",
        "1 FINISH aa A1", "1 QUEUE aa A", "1 RELEASE cc", "1 BLOCKED cc A", "1 START bb A1",
        "2 UNBLOCKED cc", "2 QUEUE cc A",
        "4 FINISH bb A1", "4 DONE bb", "4 START aa A1",
        "5 FINISH aa A1", "5 QUEUE aa A", "5 START cc A1",
        "6 FINISH cc A1", "6 DONE cc", "6 START aa A1",
        "7 FINISH aa A1", "7 DONE aa",
        "END 7", "JOB aa DONE 7 3 4 0 0", "JOB bb DONE 4 3 1 0 0", "JOB cc DONE 6 1 3 1 0", "MACHINE A1 7 5",
        "MACHINE B1 0 0", "BUFFER A 1 0", "BUFFER B 0 0",
    ]


def test_held_job_that_moves_is_not_outsourced():
    spec = spec_of(stations=(1, 1), features={
        "hold": {"queued": "STAY", "busy": "FINISH", "free_to": "TAIL"},
        "cadence": {"period": 3, "pick": "FIFO", "point": "COMMANDS"},
        "outsourcing": {"limit": 2, "extra": 1, "pick": "ARRIVING"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A9
        RELEASE at=1 name=dd prio=1 route=A2
        HOLD at=2 name=dd
        RELEASE at=3 name=bb prio=1 route=A9
        RELEASE at=3 name=cc prio=1 route=A9
        FREE at=4 name=dd
    """)
    # bb and cc, created at a multiple of 3, move at once and fill the queue of A with 2 jobs. Then, after the
    # commands of 3, the held dd is launched and moves to A: it is not checked, and it enters the state HELD instead
    # of the queue (Outsourcing, Hold). FREE puts it in the queue of A without a check, as a job that enters a queue
    # in another way than a move.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "1 RELEASE dd", "1 DEFER dd 3",
        "2 HELD dd",
        "3 RELEASE bb", "3 QUEUE bb A", "3 RELEASE cc", "3 QUEUE cc A", "3 LAUNCH dd",
        "4 FREED dd", "4 QUEUE dd A",
        "9 FINISH aa A1", "9 DONE aa", "9 START bb A1",
        "18 FINISH bb A1", "18 DONE bb", "18 START cc A1",
        "27 FINISH cc A1", "27 DONE cc", "27 START dd A1",
        "29 FINISH dd A1", "29 DONE dd",
        "END 29", "JOB aa DONE 9 9 0 0", "JOB dd DONE 29 2 23 0", "JOB bb DONE 18 9 6 0", "JOB cc DONE 27 9 15 0",
        "MACHINE A1 29 4", "MACHINE B1 0 0",
    ]


def test_held_job_moves_at_its_launch_and_compares_the_queues_then():
    spec = spec_of(stations=(1, 1), features={
        "hold": {"queued": "STAY", "busy": "FINISH", "free_to": "TAIL"},
        "alternates": {"alt": ["B", "A"], "extra": False},
        "cadence": {"period": 3, "pick": "FIFO", "point": "START"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A9
        RELEASE at=0 name=bb prio=1 route=A9
        RELEASE at=1 name=dd prio=1 route=A2
        HOLD at=2 name=dd
        RELEASE at=3 name=ee prio=1 route=A1
        FREE at=4 name=dd
    """)
    # bb goes to the alternate B at 0. At the start of 3 the held dd is launched: it moves as any other job, both
    # queues are empty so it keeps A, and it enters the state HELD instead of the queue of A (Hold). ee then enters
    # the queue of A. At 4 the freed dd enters the queue of A at its tail: FREE is not a move, so the queues are not
    # compared again, although the queue of A now holds more jobs than the queue of B.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 ALTERNATE bb B", "0 QUEUE bb B",
        "0 START aa A1", "0 START bb B1",
        "1 RELEASE dd", "1 DEFER dd 3",
        "2 HELD dd",
        "3 LAUNCH dd", "3 RELEASE ee", "3 QUEUE ee A",
        "4 FREED dd", "4 QUEUE dd A",
        "9 FINISH aa A1", "9 DONE aa", "9 FINISH bb B1", "9 DONE bb", "9 START ee A1",
        "10 FINISH ee A1", "10 DONE ee", "10 START dd A1",
        "12 FINISH dd A1", "12 DONE dd",
        "END 12", "JOB aa DONE 9 9 0", "JOB bb DONE 9 9 0", "JOB dd DONE 12 2 6", "JOB ee DONE 10 1 6",
        "MACHINE A1 12 3", "MACHINE B1 9 1",
    ]


@pytest.mark.parametrize("mode,ticks", [("ADD", 5), ("MUL", 7)])
def test_extra_tick_at_an_alternate_comes_after_the_lot_size(mode, ticks):
    spec = spec_of(stations=(1, 1), features={"lotsize": {"mode": mode},
                                              "alternates": {"alt": ["B", "A"], "extra": True}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A9
        RELEASE at=0 name=bb prio=1 route=A3 qty=2
    """)
    # bb (quantity 2) goes to the alternate B: its operation there has n + q = 5 ticks with ADD, or n × q + 1 = 7
    # with MUL (Alternates). aa, of quantity 1, has 9 ticks either way.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 ALTERNATE bb B", "0 QUEUE bb B",
        "0 START aa A1", "0 START bb B1",
        f"{ticks} FINISH bb B1", f"{ticks} DONE bb",
        "9 FINISH aa A1", "9 DONE aa",
        "END 9", "JOB aa DONE 9 9 0 1", f"JOB bb DONE {ticks} {ticks} 0 2", "MACHINE A1 9 1",
        f"MACHINE B1 {ticks} 1",
    ]


def share_with_event(names, focus, event, n_specs=12, n_workloads=10, seed=0):
    rnd = random.Random(seed)
    hits = total = 0
    for _ in range(n_specs):
        spec = with_features(sample_initial_spec(rnd), names, rnd)
        for _ in range(n_workloads):
            out = run_workload(spec.to_dict(), generate_workload(spec, rnd, (focus,)))
            hits += any(line.split()[1] == event for line in out if line[0].isdigit())
            total += 1
    return hits / total


def test_workloads_in_focus_of_outsourcing_outsource_often_with_buffers():
    # In random specs with buffers and outsourcing, about 95% of the workloads have an OUTSOURCE event.
    assert share_with_event(["buffers", "outsourcing"], "outsourcing", "OUTSOURCE") > 0.7


def test_workloads_in_focus_of_gridlock_break_gridlocks_often():
    # In random specs with buffers and gridlock, about 60% of the workloads have a GRIDLOCK event.
    assert share_with_event(["buffers", "gridlock"], "gridlock", "GRIDLOCK") > 0.35
