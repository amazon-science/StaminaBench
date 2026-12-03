"""Reserve, Shifts, Recall, Breakdowns, Last machine and Energy where they meet, on hand-checked workloads: break ticks
and recalled or down machines in the reserve line, a job that waits for its broken last machine, the setup-aware
preference before the last machine, and the power of a machine that begins a maintenance. Each expected output is
derived from the texts of the sections named in the comments."""

from factory_sim_helpers import run, spec_of


def test_break_ticks_are_not_counted_in_the_reserve_line_with_the_last_idle_machine_kept():
    spec = spec_of(stations=(2,), rule="FIFO", urgent="HIGH",
                   features={"shifts": {"period": 8, "brk": 1, "mode": "GO"},
                             "reserve": {"prio": 4, "kept": "LAST"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A9
        RELEASE at=0 name=bb prio=1 route=A1
    """)
    # Tick 7 is the only break tick before the end. At 0 both machines are idle, so aa (not urgent) starts on A1;
    # then A2 is the only idle machine and is kept: bb (not urgent) waits. aa is processed in the break (GO) and
    # ends at 9, when both machines are idle and bb starts on A1. Exactly one machine counted as idle with bb queued
    # at the end of the dispatch steps of ticks 0 to 8, except tick 7: in a break tick no machine counts as idle
    # (Shifts, Reserve). So the RESERVE line counts 8 ticks.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 START aa A1",
        "7 BREAK_START", "8 BREAK_END",
        "9 FINISH aa A1", "9 DONE aa", "9 START bb A1",
        "10 FINISH bb A1", "10 DONE bb",
        "END 10", "JOB aa DONE 9 9 0", "JOB bb DONE 10 1 9", "MACHINE A1 10 2", "MACHINE A2 0 0", "RESERVE A 8",
    ]


def test_break_ticks_are_not_counted_in_the_reserve_line_with_the_top_machine_kept():
    spec = spec_of(stations=(2,), rule="FIFO", urgent="HIGH",
                   features={"shifts": {"period": 8, "brk": 1, "mode": "STOP"},
                             "reserve": {"prio": 4, "kept": "TOP"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A9
        RELEASE at=0 name=bb prio=1 route=A1
    """)
    # A2 is kept, so neither job, both not urgent, ever starts on it: aa starts on A1 and bb waits. aa is not
    # processed in the break tick 7 (STOP), so it is processed in ticks 0 to 6, 8 and 9 and ends at 10. A2 is idle
    # with bb queued at the end of the dispatch steps of ticks 0 to 9; tick 7 is a break tick, in which A2 does not
    # count as idle (Reserve), so the line counts 9 ticks.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 START aa A1",
        "7 BREAK_START", "8 BREAK_END",
        "10 FINISH aa A1", "10 DONE aa", "10 START bb A1",
        "11 FINISH bb A1", "11 DONE bb",
        "END 11", "JOB aa DONE 10 9 0", "JOB bb DONE 11 1 10", "MACHINE A1 10 2", "MACHINE A2 0 0", "RESERVE A 9",
    ]


def test_machine_whose_job_was_recalled_does_not_count_as_idle_for_the_reserve():
    spec = spec_of(stations=(2,), rule="FIFO", urgent="LOW", resume=True,
                   features={"recall": {"to": "TAIL", "rest": True}, "reserve": {"prio": 4, "kept": "LAST"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A9
        RELEASE at=1 name=bb prio=7 route=A2
        RECALL at=2 machine=A1
    """)
    # Urgent is 1 to 4: aa is urgent and bb is not. At 0 aa takes A1. At 1 A2 is the only idle machine and is kept:
    # bb waits (tick 1 counts). At 2 aa is recalled with 7 ticks left and enters the queue at its tail, after bb.
    # A1 does not count as idle in that dispatch step (Recall), so A2 is the only idle machine and is kept: bb
    # cannot start, and the urgent aa starts on A2. No machine counts as idle at the end of that step, so tick 2
    # does not count. From 3 to 8 A1 is the only idle machine and is kept (6 ticks). aa ends at 9, and bb starts on
    # A1 with both machines idle.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "1 RELEASE bb", "1 QUEUE bb A",
        "2 RECALLED aa A1", "2 QUEUE aa A", "2 START aa A2",
        "9 FINISH aa A2", "9 DONE aa", "9 START bb A1",
        "11 FINISH bb A1", "11 DONE bb",
        "END 11", "JOB aa DONE 9 9 0", "JOB bb DONE 11 2 8", "MACHINE A1 4 2", "MACHINE A2 7 1", "RESERVE A 7",
    ]


def test_job_off_a_broken_machine_waits_for_it_as_its_last_machine():
    spec = spec_of(stations=(2,), rule="FIFO",
                   features={"breakdowns": {"mode": "TAIL"}, "lastmachine": {"wait": True}})
    out = run(spec, """
        RELEASE at=0 name=bb prio=2 route=A4
        DOWN at=1 machine=A1
        UP at=6 machine=A1
    """)
    # bb starts on A1 at 0. The DOWN at 1 puts it back in the queue with 3 ticks left; A1 stays its last machine
    # (Breakdowns), so it cannot start on the idle A2 and waits until A1 is up at 6. It is processed in ticks 6 to
    # 8. A1 is down in the run steps of ticks 1 to 5.
    assert out == [
        "0 RELEASE bb", "0 QUEUE bb A", "0 START bb A1",
        "1 DOWN A1", "1 QUEUE bb A",
        "6 UP A1", "6 START bb A1",
        "9 FINISH bb A1", "9 DONE bb",
        "END 9", "JOB bb DONE 9 4 5", "MACHINE A1 4 2", "MACHINE A2 0 0",
        "DOWNTIME A1 1 5", "DOWNTIME A2 0 0",
    ]


def test_setup_aware_preference_comes_before_the_last_machine():
    spec = spec_of(stations=(2, 1), rule="FIFO",
                   features={"setups": {"first": False, "ticks": 1}, "setupaware": {"blank": "MATCH"},
                             "lastmachine": {"wait": False}})
    out = run(spec, """
        RELEASE at=0 name=kk prio=1 route=A3 fam=1
        RELEASE at=0 name=jj prio=1 route=A1,B1,A1 fam=1
        RELEASE at=1 name=mm prio=1 route=A1 fam=2
    """)
    # At 0 kk takes A1 and jj takes A2, both without a setup (no family). At 1 jj ends at A2 and moves to B, where it
    # starts on B1; mm (family 2) takes A2 with a setup, done in the run step of 1, and is processed at 2. At 2 jj
    # enters the queue of A; both machines are busy. At 3 kk and mm end. A1 has family 1 and matches jj, while A2,
    # its last machine, has family 2: the setup-aware preference comes first (Last machine), so jj starts on A1.
    assert out == [
        "0 RELEASE kk", "0 QUEUE kk A", "0 RELEASE jj", "0 QUEUE jj A", "0 START kk A1", "0 START jj A2",
        "1 FINISH jj A2", "1 QUEUE jj B", "1 RELEASE mm", "1 QUEUE mm A", "1 START mm A2", "1 SETUP A2 2",
        "1 START jj B1",
        "2 FINISH jj B1", "2 QUEUE jj A",
        "3 FINISH kk A1", "3 DONE kk", "3 FINISH mm A2", "3 DONE mm", "3 START jj A1",
        "4 FINISH jj A1", "4 DONE jj",
        "END 4", "JOB kk DONE 3 3 0", "JOB jj DONE 4 3 1", "JOB mm DONE 3 1 0",
        "MACHINE A1 4 2", "MACHINE A2 2 2", "MACHINE B1 1 1",
        "SETUPS A1 1 0", "SETUPS A2 2 1", "SETUPS B1 1 0",
    ]


def test_two_idle_machines_keep_none_so_a_job_that_is_not_urgent_takes_the_highest_number():
    spec = spec_of(stations=(2,), rule="FIFO", urgent="HIGH", machine_pick="IDLE",
                   features={"reserve": {"prio": 5, "kept": "LAST"}})
    out = run(spec, """
        RELEASE at=0 name=uu prio=9 route=A2
        RELEASE at=2 name=nn prio=1 route=A1
    """)
    # uu takes A1 at 0 (both idle since 0, A1 first in machine order) and ends at 2. At 2 both machines are idle, so
    # no machine is kept: nn, not urgent, starts on A2, idle since 0, the longest (Reserve: the kept machine is the
    # only idle machine, not the idle machine with the highest number). No job was queued at the end of a dispatch
    # step, so the RESERVE line is 0.
    assert out == [
        "0 RELEASE uu", "0 QUEUE uu A", "0 START uu A1",
        "2 FINISH uu A1", "2 DONE uu", "2 RELEASE nn", "2 QUEUE nn A", "2 START nn A2",
        "3 FINISH nn A2", "3 DONE nn",
        "END 3", "JOB uu DONE 2 2 0", "JOB nn DONE 3 1 0", "MACHINE A1 2 1", "MACHINE A2 1 1", "RESERVE A 0",
    ]


def test_machine_that_begins_a_maintenance_after_its_job_left_draws_power_to_the_end_of_the_tick():
    spec = spec_of(stations=(1, 1), rule="FIFO",
                   features={"maintenance": {"every": 3, "ticks": 2, "clear": False},
                             "energy": {"limit": 2, "release": "TICK", "setup_draws": True}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A1
        RELEASE at=0 name=ab prio=1 route=A1
        RELEASE at=0 name=ac prio=1 route=A1
        RELEASE at=0 name=bb prio=1 route=B5
    """)
    # aa, ab and ac take A1 at 0, 1 and 2, and bb holds B1 from 0 to 5. At 3 ac leaves A1 after its third start, so
    # A1 begins a maintenance before the first station is served. It still draws power until the end of tick 3, as a
    # job left it in that tick (Energy). So 2 machines draw power at the end of the dispatch steps of ticks 0 to 3,
    # and 1 at tick 4: peak 2 and full 4. The simulation ends at 5, before the maintenance ends.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE ab", "0 QUEUE ab A", "0 RELEASE ac", "0 QUEUE ac A",
        "0 RELEASE bb", "0 QUEUE bb B", "0 START aa A1", "0 START bb B1",
        "1 FINISH aa A1", "1 DONE aa", "1 START ab A1",
        "2 FINISH ab A1", "2 DONE ab", "2 START ac A1",
        "3 FINISH ac A1", "3 DONE ac", "3 MAINT_START A1",
        "5 FINISH bb B1", "5 DONE bb",
        "END 5", "JOB aa DONE 1 1 0", "JOB ab DONE 2 1 1", "JOB ac DONE 3 1 2", "JOB bb DONE 5 5 0",
        "MACHINE A1 3 3", "MACHINE B1 5 1", "MAINTENANCE A1 0 1", "MAINTENANCE B1 1 0", "ENERGY 2 4",
    ]


def test_down_machines_are_not_counted_as_idle_by_the_reserve():
    spec = spec_of(stations=(3,), rule="FIFO", urgent="HIGH",
                   features={"breakdowns": {"mode": "STAY"}, "reserve": {"prio": 5, "kept": "LAST"}})
    out = run(spec, """
        DOWN at=0 machine=A2
        DOWN at=0 machine=A3
        RELEASE at=0 name=nn prio=1 route=A2
        UP at=3 machine=A3
    """)
    # A2 and A3 are down from 0 and hold no job, but a down machine does not count as idle (Breakdowns), and the
    # reserve counts only the machines that count as idle (Reserve). So from 0 to 2 A1 is the only idle machine and
    # is kept: nn, not urgent, waits, and these 3 ticks count. At 3 A3 is up, two machines count as idle, and nn
    # starts on A1, the first in machine order. A2 stays down until the end.
    assert out == [
        "0 DOWN A2", "0 DOWN A3", "0 RELEASE nn", "0 QUEUE nn A",
        "3 UP A3", "3 START nn A1",
        "5 FINISH nn A1", "5 DONE nn",
        "END 5", "JOB nn DONE 5 2 3", "MACHINE A1 2 1", "MACHINE A2 0 0", "MACHINE A3 0 0",
        "DOWNTIME A1 0 0", "DOWNTIME A2 1 5", "DOWNTIME A3 1 3", "RESERVE A 3",
    ]


def test_kept_machine_whose_job_was_recalled_is_not_counted_in_the_reserve_line():
    spec = spec_of(stations=(2,), rule="FIFO", urgent="HIGH", resume=True,
                   features={"recall": {"to": "HEAD", "rest": True}, "reserve": {"prio": 5, "kept": "TOP"}})
    out = run(spec, """
        RELEASE at=0 name=uu prio=9 route=A5
        RELEASE at=0 name=vv prio=9 route=A5
        RELEASE at=0 name=nn prio=1 route=A1
        RECALL at=2 machine=A2
    """)
    # A2 is kept. The urgent uu and vv take A1 and A2 at 0; nn, not urgent, waits for A1. At 2 vv is recalled from
    # A2 with 3 ticks left and goes to the head of the queue. A2 holds no job but does not count as idle at 2
    # (Recall), so tick 2 does not count for the RESERVE line (Reserve). At 3 vv takes A2 again. At 5 uu ends and nn
    # starts on A1. A2 is never idle and counted with nn queued, so the line is 0.
    assert out == [
        "0 RELEASE uu", "0 QUEUE uu A", "0 RELEASE vv", "0 QUEUE vv A", "0 RELEASE nn", "0 QUEUE nn A",
        "0 START uu A1", "0 START vv A2",
        "2 RECALLED vv A2", "2 QUEUE vv A",
        "3 START vv A2",
        "5 FINISH uu A1", "5 DONE uu", "5 START nn A1",
        "6 FINISH nn A1", "6 DONE nn", "6 FINISH vv A2", "6 DONE vv",
        "END 6", "JOB uu DONE 5 5 0", "JOB vv DONE 6 5 1", "JOB nn DONE 6 1 5", "MACHINE A1 6 2",
        "MACHINE A2 5 2", "RESERVE A 0",
    ]
