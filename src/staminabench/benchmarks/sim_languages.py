"""The languages an agent can write a simulator in, for the five simulator domains.

The tests of these domains run `bash run_sim.sh <workload_file>` and compare its stdout, so they never see the
language. A language changes only what the README and the turn messages say, and the image must have its toolchain.
To add one, add an entry to LANGUAGES. A language without an entry gets the rules of `generic`.
"""

from typing import NamedTuple


class Language(NamedTuple):
    """What the README and the turn messages tell an agent that writes the simulator in this language."""
    run_line: str  # the last line of the example run_sim.sh
    build_rule: str  # the README paragraph on builds
    turn_reminder: str  # the last line of every turn message


LANGUAGES = {
    "python": Language(run_line='exec python3 "$DIR/sim.py" "$@"', build_rule="",
                       turn_reminder="Ensure the simulator still runs with: bash run_sim.sh <workload_file>\n"),
    "C": Language(
        run_line='exec "$DIR/sim" "$@"',
        build_rule=("\nBuild the simulator with gcc, which is installed, before you finish each turn. The tests "
                    "run\n`run_sim.sh` on the files in your workspace as they are, and a build that `run_sim.sh`\n"
                    "starts counts toward the time limit of the workload.\n"),
        turn_reminder=("Rebuild the simulator before you finish, and ensure it still runs with: "
                       "bash run_sim.sh <workload_file>\n")),
}


def generic(name: str) -> Language:
    """The rules for a language without an entry in LANGUAGES."""
    return Language(
        run_line=f'# Your command that runs the {name} simulator on the workload file, e.g.:\n# exec "$DIR/sim" "$@"',
        build_rule=("\nIf the simulator needs a build, build it before you finish each turn. The tests run\n"
                    "`run_sim.sh` on the files in your workspace as they are, and a build that `run_sim.sh`\n"
                    "starts counts toward the time limit of the workload.\n"),
        turn_reminder=("If the simulator needs a build, rebuild it before you finish, and ensure it still runs "
                       "with: bash run_sim.sh <workload_file>\n"))


def language(name: str) -> Language:
    return LANGUAGES[name] if name in LANGUAGES else generic(name)
