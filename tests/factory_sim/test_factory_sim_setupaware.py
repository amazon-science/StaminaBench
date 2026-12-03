"""Setup-aware dispatch on hand-checked workloads: the three treatments of a machine without a family, under the
LOWEST and the IDLE machine choice, and a down machine that leaves a machine without a family first in order."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

SETUPS = {"ticks": 1, "first": False}


def aware(blank, machine_pick="LOWEST", extra=None):
    features = {"setups": SETUPS, "setupaware": {"blank": blank}}
    features.update(extra or {})
    return spec_of(stations=(3,), machine_pick=machine_pick, features=features)


LOWEST_WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A2 fam=1
    RELEASE at=0 name=bbb prio=5 route=A2 fam=2
    RELEASE at=2 name=ccc prio=5 route=A1 fam=3
    RELEASE at=2 name=ddd prio=5 route=A1 fam=2
"""
LOWEST_HEAD = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
    "2 FINISH aaa A1", "2 DONE aaa", "2 FINISH bbb A2", "2 DONE bbb",
    "2 RELEASE ccc", "2 QUEUE ccc A", "2 RELEASE ddd", "2 QUEUE ddd A",
]


def test_blank_machine_under_the_lowest_choice():
    # At 0 no machine has a family: aaa takes A1 and bbb A2 under every treatment, without setups (first is off).
    # At 2, ccc (family 3) finds A1 (family 1), A2 (family 2) and A3 (no family) idle. With MATCH, A3 matches it;
    # with NEXT no machine matches, and A3 comes second, before the machines of other families: ccc starts on A3
    # without a setup either way. ddd (family 2) then takes A2, which matches it.
    for blank in ("MATCH", "NEXT"):
        assert run(aware(blank), LOWEST_WORKLOAD) == LOWEST_HEAD + [
            "2 START ccc A3", "2 START ddd A2",
            "3 FINISH ddd A2", "3 DONE ddd", "3 FINISH ccc A3", "3 DONE ccc",
            "END 3", "JOB aaa DONE 2 2 0", "JOB bbb DONE 2 2 0", "JOB ccc DONE 3 1 0", "JOB ddd DONE 3 1 0",
            "MACHINE A1 2 1", "MACHINE A2 3 2", "MACHINE A3 1 1", "SETUPS A1 1 0", "SETUPS A2 2 0", "SETUPS A3 3 0",
        ], blank
    # With OTHER, A3 is like a machine of another family: nothing matches ccc, so the core choice puts it on A1, the
    # first in machine order, with a setup (run step 2); ccc is processed at 3 and ends at 4.
    assert run(aware("OTHER"), LOWEST_WORKLOAD) == LOWEST_HEAD + [
        "2 START ccc A1", "2 SETUP A1 3", "2 START ddd A2",
        "3 FINISH ddd A2", "3 DONE ddd",
        "4 FINISH ccc A1", "4 DONE ccc",
        "END 4", "JOB aaa DONE 2 2 0", "JOB bbb DONE 2 2 0", "JOB ccc DONE 4 1 0", "JOB ddd DONE 3 1 0",
        "MACHINE A1 3 2", "MACHINE A2 3 2", "MACHINE A3 0 0", "SETUPS A1 3 1", "SETUPS A2 2 0", "SETUPS A3 - 0",
    ]


def test_match_and_next_differ_when_a_down_machine_was_passed_over():
    workload = """
        DOWN at=0 machine=A1
        RELEASE at=0 name=aaa prio=5 route=A1 fam=2
        UP at=1 machine=A1
        RELEASE at=2 name=bbb prio=5 route=A1 fam=2
    """
    # A1 is down at 0, so aaa takes A2, which gets family 2. A1 is up again at 1, still without a family. At 2,
    # bbb (family 2) finds A1 (no family) and A2 (family 2) idle. With MATCH both match it and the first in machine
    # order, A1, wins; with NEXT only A2 matches it. A1 was down in the run step of 0 only.
    head = ["0 DOWN A1", "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A2", "1 FINISH aaa A2", "1 DONE aaa",
            "1 UP A1", "2 RELEASE bbb", "2 QUEUE bbb A"]
    def spec(blank):
        return spec_of(stations=(2,), features={"setups": SETUPS, "setupaware": {"blank": blank},
                                                "breakdowns": {"mode": "HEAD"}})
    assert run(spec("MATCH"), workload) == head + [
        "2 START bbb A1", "3 FINISH bbb A1", "3 DONE bbb",
        "END 3", "JOB aaa DONE 1 1 0", "JOB bbb DONE 3 1 0", "MACHINE A1 1 1", "MACHINE A2 1 1",
        "SETUPS A1 2 0", "SETUPS A2 2 0", "DOWNTIME A1 1 1", "DOWNTIME A2 0 0",
    ]
    assert run(spec("NEXT"), workload) == head + [
        "2 START bbb A2", "3 FINISH bbb A2", "3 DONE bbb",
        "END 3", "JOB aaa DONE 1 1 0", "JOB bbb DONE 3 1 0", "MACHINE A1 0 0", "MACHINE A2 2 2",
        "SETUPS A1 - 0", "SETUPS A2 2 0", "DOWNTIME A1 1 1", "DOWNTIME A2 0 0",
    ]


def test_idle_choice_among_matching_machines():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A1 fam=1
        RELEASE at=0 name=bbb prio=5 route=A2 fam=1
        RELEASE at=3 name=ccc prio=5 route=A1 fam=1
    """
    # IDLE choice. At 0 every machine is idle since 0: aaa takes A1 and bbb A2 (first in machine order), both
    # family 1. aaa leaves A1 at 1, bbb leaves A2 at 2. At 3, ccc (family 1) finds A1 (family 1, idle since 1), A2
    # (family 1, idle since 2) and A3 (no family, idle since 0). With NEXT, A1 and A2 match it, and A1 has been
    # idle the longest of them. With MATCH, all three match and A3 has been idle the longest.
    head = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
            "1 FINISH aaa A1", "1 DONE aaa", "2 FINISH bbb A2", "2 DONE bbb", "3 RELEASE ccc", "3 QUEUE ccc A"]
    jobs = ["END 4", "JOB aaa DONE 1 1 0", "JOB bbb DONE 2 2 0", "JOB ccc DONE 4 1 0"]
    assert run(aware("NEXT", "IDLE"), workload) == head + ["3 START ccc A1", "4 FINISH ccc A1", "4 DONE ccc"] + jobs + [
        "MACHINE A1 2 2", "MACHINE A2 2 1", "MACHINE A3 0 0", "SETUPS A1 1 0", "SETUPS A2 1 0", "SETUPS A3 - 0",
    ]
    assert run(aware("MATCH", "IDLE"), workload) == head + ["3 START ccc A3", "4 FINISH ccc A3", "4 DONE ccc"] + jobs + [
        "MACHINE A1 1 1", "MACHINE A2 2 1", "MACHINE A3 1 1", "SETUPS A1 1 0", "SETUPS A2 1 0", "SETUPS A3 1 0",
    ]


def test_setupaware_smoke_and_witnesses():
    smoke(["setupaware"], n_specs=8, n_workloads=10)
    smoke(["setupaware", "cancel", "fixtures", "breakdowns", "maintenance", "shifts"], n_specs=8, n_workloads=10,
          seed=1)
    found = witnessed_changes("setupaware", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A machine that has no family", 0) >= 8, found
