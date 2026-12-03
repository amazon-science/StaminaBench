"""The rule SRPT on hand-checked workloads: the fewest ticks left first, the preemption of the job with the most ticks
left when the margin allows it, the last machine among equals, the progress of a preempted job, and a tool that
limits the preemption to its holder."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def srpt(margin, ties="QUEUE", stations=(1,), resume=True, extra=None):
    features = {"srpt": {"margin": margin, "ties": ties}}
    features.update(extra or {})
    return spec_of(stations=stations, rule="SRPT", resume=resume, preempted_to="TAIL", features=features)


THREE = """
    RELEASE at=0 name=aaa prio=7 route=A6
    RELEASE at=2 name=bbb prio=5 route=A3
    RELEASE at=3 name=ccc prio=5 route=A1
"""
HEAD = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "2 RELEASE bbb", "2 QUEUE bbb A"]


def test_margin_two():
    # At 2, aaa has 4 ticks left and bbb 3: 4 − 3 < 2, no preemption. At 3, ccc (1) is first in rule order and aaa
    # has 3 left: 3 − 1 = 2, so ccc preempts aaa, which enters the queue at its tail with its 3 ticks left. bbb and
    # aaa then both have 3 left: with ties QUEUE, bbb goes first in queue order; with URGENT, aaa (7) goes first.
    preempt = ["3 RELEASE ccc", "3 QUEUE ccc A", "3 PREEMPT aaa A1", "3 QUEUE aaa A", "3 START ccc A1",
               "4 FINISH ccc A1", "4 DONE ccc"]
    assert run(srpt(2), THREE) == HEAD + preempt + [
        "4 START bbb A1", "7 FINISH bbb A1", "7 DONE bbb", "7 START aaa A1", "10 FINISH aaa A1", "10 DONE aaa",
        "END 10", "JOB aaa DONE 10 6 4", "JOB bbb DONE 7 3 2", "JOB ccc DONE 4 1 0", "MACHINE A1 10 4",
    ]
    assert run(srpt(2, ties="URGENT"), THREE) == HEAD + preempt + [
        "4 START aaa A1", "7 FINISH aaa A1", "7 DONE aaa", "7 START bbb A1", "10 FINISH bbb A1", "10 DONE bbb",
        "END 10", "JOB aaa DONE 7 6 1", "JOB bbb DONE 10 3 5", "JOB ccc DONE 4 1 0", "MACHINE A1 10 4",
    ]


def test_margin_one():
    # At 2, 4 − 3 ≥ 1: bbb preempts aaa. aaa, now queued with 4 left, cannot preempt bbb (3). At 3, ccc preempts bbb
    # (2 left); bbb (2) then goes before aaa (4).
    assert run(srpt(1), THREE) == HEAD + [
        "2 PREEMPT aaa A1", "2 QUEUE aaa A", "2 START bbb A1",
        "3 RELEASE ccc", "3 QUEUE ccc A", "3 PREEMPT bbb A1", "3 QUEUE bbb A", "3 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc", "4 START bbb A1", "6 FINISH bbb A1", "6 DONE bbb", "6 START aaa A1",
        "10 FINISH aaa A1", "10 DONE aaa",
        "END 10", "JOB aaa DONE 10 6 4", "JOB bbb DONE 6 3 1", "JOB ccc DONE 4 1 0", "MACHINE A1 10 5",
    ]


WIDE = """
    RELEASE at=0 name=aaa prio=5 route=A5
    RELEASE at=0 name=bbb prio=5 route=A4
    RELEASE at=0 name=ccc prio=5 route=A5
    RELEASE at=2 name=ddd prio=5 route=A1
"""
WIDE_HEAD = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
    "0 START bbb A1", "0 START aaa A2", "0 START ccc A3",
    "2 RELEASE ddd", "2 QUEUE ddd A", "2 PREEMPT ccc A3", "2 QUEUE ccc A", "2 START ddd A3",
    "3 FINISH ddd A3", "3 DONE ddd", "3 START ccc A3", "4 FINISH bbb A1", "4 DONE bbb", "5 FINISH aaa A2",
    "5 DONE aaa",
]


def test_most_ticks_left_and_the_last_machine_among_equals():
    # At 0 the rule order is bbb (4), aaa, ccc (5, queue order): they take A1, A2, A3. At 2, bbb has 2 left, aaa and
    # ccc 3: ddd (1) preempts ccc, on A3, the last of the two in machine order. ccc (3 left) then cannot preempt aaa
    # (3), and it starts on A3 again at 3, when ddd is done, with its 3 ticks left.
    assert run(srpt(1, stations=(3,)), WIDE) == WIDE_HEAD + [
        "6 FINISH ccc A3", "6 DONE ccc",
        "END 6", "JOB aaa DONE 5 5 0", "JOB bbb DONE 4 4 0", "JOB ccc DONE 6 5 1", "JOB ddd DONE 3 1 0",
        "MACHINE A1 4 1", "MACHINE A2 5 1", "MACHINE A3 6 3",
    ]
    # When a preempted job loses its progress, ccc has 5 ticks left again and ends at 8.
    assert run(srpt(1, stations=(3,), resume=False), WIDE) == WIDE_HEAD + [
        "8 FINISH ccc A3", "8 DONE ccc",
        "END 8", "JOB aaa DONE 5 5 0", "JOB bbb DONE 4 4 0", "JOB ccc DONE 8 7 1", "JOB ddd DONE 3 1 0",
        "MACHINE A1 4 1", "MACHINE A2 5 1", "MACHINE A3 8 3",
    ]


def test_a_tool_limits_the_victims_to_its_holder():
    workload = """
        RELEASE at=0 name=xxx prio=5 route=A9
        RELEASE at=0 name=aaa prio=5 route=B1,T1,A4
        RELEASE at=2 name=ddd prio=5 route=B1,T1,A1
    """
    # aaa takes tool 1 when it starts on A2 at 1. At 3, ddd needs tool 1 and has 1 tick left; xxx on A1 has the most
    # ticks left (6), but the tool leaves only aaa, its holder (2 left), as a victim: 2 − 1 ≥ 1, so ddd preempts
    # aaa and takes the tool. aaa gets it back when ddd ends at 4. Tool 1 is held in the run steps 1 to 5.
    spec = srpt(1, stations=(2, 1), extra={"tooling": {"blocked": "SKIP", "clean": 0}})
    assert run(spec, workload) == [
        "0 RELEASE xxx", "0 QUEUE xxx A", "0 RELEASE aaa", "0 QUEUE aaa B", "0 START xxx A1", "0 START aaa B1",
        "1 FINISH aaa B1", "1 QUEUE aaa A", "1 START aaa A2",
        "2 RELEASE ddd", "2 QUEUE ddd B", "2 START ddd B1",
        "3 FINISH ddd B1", "3 QUEUE ddd A", "3 PREEMPT aaa A2", "3 QUEUE aaa A", "3 START ddd A2",
        "4 FINISH ddd A2", "4 DONE ddd", "4 START aaa A2",
        "6 FINISH aaa A2", "6 DONE aaa",
        "9 FINISH xxx A1", "9 DONE xxx",
        "END 9", "JOB xxx DONE 9 9 0", "JOB aaa DONE 6 5 1", "JOB ddd DONE 4 2 0",
        "MACHINE A1 9 1", "MACHINE A2 5 3", "MACHINE B1 2 2", "TOOL 1 3 5", "TOOL 2 0 0", "TOOL 3 0 0",
    ]


def test_a_job_in_its_setup_keeps_its_ticks_left():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A3 fam=1
        RELEASE at=1 name=bbb prio=5 route=A2 fam=1
    """
    # A1 has no family and needs a setup for aaa: the run steps 0 and 1 set it up, so aaa still has 3 ticks left at
    # 1 and bbb (2) preempts it. A1 keeps family 1, so neither bbb nor aaa, when it starts again at 3, needs a setup.
    spec = srpt(1, extra={"setups": {"ticks": 2, "first": True}})
    assert run(spec, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "0 SETUP A1 1",
        "1 RELEASE bbb", "1 QUEUE bbb A", "1 PREEMPT aaa A1", "1 QUEUE aaa A", "1 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START aaa A1", "6 FINISH aaa A1", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 3 2", "JOB bbb DONE 3 2 0", "MACHINE A1 5 3", "SETUPS A1 1 1",
    ]


def test_srpt_smoke_and_witnesses():
    smoke(["srpt"], n_specs=10, n_workloads=10)
    smoke(["srpt", "tooling", "operators", "eligibility", "breakdowns", "setups", "speeds", "hold", "cancel",
           "energy", "kanban", "reserve", "shifts"], n_specs=6, n_workloads=10, seed=1)
    found = witnessed_changes("srpt", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert sum(v for k, v in found.items() if k != "add") >= 8, found
