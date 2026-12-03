"""Energy: the power limit in the dispatch step, a machine that a job leaves (at once or until the end of the tick),
machines in a setup, and preemption under the limit, on hand-checked workloads."""

import random

from factory_sim_helpers import run, smoke, spec_of, with_features, witnessed_changes

from staminabench.benchmarks.factory_sim.changes import add_feature_step, apply_all, param_steps, telling_workload
from staminabench.benchmarks.factory_sim.sampling import sample_initial_spec


def test_limit_keeps_idle_machines_of_other_stations_from_counting_as_idle():
    spec = spec_of(stations=(2, 1), features={"energy": {"limit": 2, "release": "NOW", "setup_draws": True}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=A2
        RELEASE at=0 name=ccc prio=5 route=B1
    """)
    # At 0 aaa and bbb start on A1 and A2, so 2 machines draw power when B is served: B1 does not count as idle and
    # ccc waits. At 2 bbb leaves A2, which stops drawing at once (NOW): 1 machine draws, and ccc starts on B1.
    # At the end of the dispatch steps of ticks 0, 1 and 2, 2 machines draw power: peak 2, full 3.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1", "0 START bbb A2",
        "2 FINISH bbb A2", "2 DONE bbb", "2 START ccc B1",
        "3 FINISH aaa A1", "3 DONE aaa", "3 FINISH ccc B1", "3 DONE ccc",
        "END 3", "JOB aaa DONE 3 3 0", "JOB bbb DONE 2 2 0", "JOB ccc DONE 3 1 2",
        "MACHINE A1 3 1", "MACHINE A2 2 1", "MACHINE B1 1 1", "ENERGY 2 3",
    ]


def test_machine_that_a_job_left_draws_until_the_end_of_the_tick():
    spec = spec_of(stations=(2, 1), features={"energy": {"limit": 2, "release": "TICK", "setup_draws": True}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1
        RELEASE at=0 name=bbb prio=5 route=A3
        RELEASE at=0 name=ccc prio=5 route=B2
        RELEASE at=1 name=ddd prio=5 route=A1
    """)
    # At 1 aaa left A1, which draws until the end of tick 1 (TICK): A1 and A2 draw, so A1 counts as idle all the
    # same and ddd starts on it, while B1 does not count as idle. At 2 ddd left A1, which again draws until the end
    # of the tick, with A2: ccc still waits. At 3 bbb leaves A2; A1 no longer draws (its job left it at 2), so 1
    # machine draws and ccc starts on B1. Ticks 0 to 3 end their dispatch steps with 2 machines drawing, tick 4
    # with 1: peak 2, full 4.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 DONE aaa", "1 RELEASE ddd", "1 QUEUE ddd A", "1 START ddd A1",
        "2 FINISH ddd A1", "2 DONE ddd",
        "3 FINISH bbb A2", "3 DONE bbb", "3 START ccc B1",
        "5 FINISH ccc B1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 1 1 0", "JOB bbb DONE 3 3 0", "JOB ccc DONE 5 2 3", "JOB ddd DONE 2 1 0",
        "MACHINE A1 2 2", "MACHINE A2 3 1", "MACHINE B1 2 1", "ENERGY 2 4",
    ]


def test_machine_in_a_setup_draws_no_power():
    spec = spec_of(stations=(1, 1, 1), features={
        "setups": {"ticks": 2, "first": False},
        "energy": {"limit": 2, "release": "NOW", "setup_draws": False}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1 fam=1
        RELEASE at=0 name=bbb prio=5 route=A3 fam=2
        RELEASE at=0 name=ccc prio=5 route=B2
        RELEASE at=1 name=ddd prio=5 route=C1
    """)
    # At 1 aaa left A1, so only B1 draws; bbb starts on A1 with a setup (family 1 to 2), and A1 does not draw while
    # the setup lasts, so 1 machine draws when C is served and ddd starts on C1. A1 is in its setup in the run steps
    # of ticks 1 and 2, so at the end of the dispatch step of tick 2 no machine draws; bbb is processed from tick 3
    # on. Ticks: 0 -> 2 machines, 1 -> 2, 2 -> 0, 3, 4, 5 -> 1: peak 2, full 2.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1", "0 START ccc B1",
        "1 FINISH aaa A1", "1 DONE aaa", "1 RELEASE ddd", "1 QUEUE ddd C", "1 START bbb A1", "1 SETUP A1 2",
        "1 START ddd C1",
        "2 FINISH ccc B1", "2 DONE ccc", "2 FINISH ddd C1", "2 DONE ddd",
        "6 FINISH bbb A1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 1 1 0", "JOB bbb DONE 6 3 1", "JOB ccc DONE 2 2 0", "JOB ddd DONE 2 1 0",
        "MACHINE A1 4 2", "MACHINE B1 2 1", "MACHINE C1 1 1",
        "SETUPS A1 2 1", "SETUPS B1 1 0", "SETUPS C1 1 0", "ENERGY 2 2",
    ]


def test_preemption_under_the_limit_keeps_the_count():
    spec = spec_of(stations=(2, 1), rule="PRIORITY", preempt=True, urgent="HIGH",
                   features={"energy": {"limit": 2, "release": "NOW", "setup_draws": True}})
    out = run(spec, """
        RELEASE at=0 name=low prio=1 route=A5
        RELEASE at=0 name=mid prio=2 route=B5
        RELEASE at=1 name=top prio=9 route=A1
    """)
    # At 1 A1 and B1 draw, so A2 does not count as idle: top cannot start, and it preempts low (1), the least urgent
    # job on a machine of A, as when no machine of A is idle. The count stays 2. At 2 top left A1: 1 machine draws,
    # both machines of A count as idle, and low starts on A1, the first in machine order, with its 3 ticks left.
    assert out == [
        "0 RELEASE low", "0 QUEUE low A", "0 RELEASE mid", "0 QUEUE mid B", "0 START low A1", "0 START mid B1",
        "1 RELEASE top", "1 QUEUE top A", "1 PREEMPT low A1", "1 QUEUE low A", "1 START top A1",
        "2 FINISH top A1", "2 DONE top", "2 START low A1",
        "5 FINISH mid B1", "5 DONE mid",
        "6 FINISH low A1", "6 DONE low",
        "END 6", "JOB low DONE 6 5 1", "JOB mid DONE 5 5 0", "JOB top DONE 2 1 0",
        "MACHINE A1 6 3", "MACHINE A2 0 0", "MACHINE B1 5 1", "ENERGY 2 5",
    ]


def test_energy_smoke_and_witnesses():
    smoke(["energy", "reserve", "outsourcing", "fixtures", "cancel", "setups"], n_specs=12, n_workloads=12, seed=3)
    found = witnessed_changes("energy", n_specs=10)
    assert found.get("add", 0) >= 8, found
    for key in ("A machine that a job leaves", "The power limit is"):
        assert found.get(key, 0) >= 7, (key, found)


def test_setup_change_has_witnesses_with_setups_on():
    rnd = random.Random(1)
    found = 0
    for _ in range(8):
        spec = with_features(sample_initial_spec(rnd), ["setups"], rnd)
        after = apply_all(spec, [add_feature_step(spec, "energy", rnd)])
        step = next(s for s in param_steps(after, rnd) if s.summary.startswith("A machine in a setup"))
        found += telling_workload(step.patch(after), after, step.focus, rnd) is not None
    assert found >= 6, found
