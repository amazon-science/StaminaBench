Requirements:
1. Implement the production simulator that matches the specification in
   `initial_specification.md`, and apply the changes that are requested in
   later turns;
2. You MUST create a script called `run_sim.sh` that runs your simulator;
3. You must use the ${LANG} programming language. Its standard library is
   sufficient, and you may use any installed third-party packages.

Required script:
Create a file called `run_sim.sh` that:
- Is invoked as `bash run_sim.sh <workload_file>`, from your workspace
  directory;
- `<workload_file>` is a path to a text file with one command per line, as
  described in the specification;
- Writes the event log and the end-of-run report to STDOUT, as described in
  the specification;
- Exits with code 0. Anything on stderr is ignored.

Example run_sim.sh:
```bash
#!/bin/bash
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
${RUN_LINE}
```
${BUILD_RULE}
Output format rules:
- Write nothing to stdout except the lines the specification defines (no logs,
  no banners);
- The order of output lines matters and is checked by the tests;
- Within a line, fields are separated by single spaces. Blank lines in the
  output are ignored;
- The machine configuration and every setting of the specification are part
  of the specification. Your simulator must build them in; they are not
  passed to it at run time.

Testing:
- The evaluation is fully automated. A test suite writes workload files, runs
  your simulator on each of them, and compares its stdout with the expected
  output. ${ATTEMPTS} You are not talking to a human and cannot ask
  clarifying questions;
- Test your implementation yourself during development. Write small workload
  files and check the output carefully against the specification;
- You will be asked to modify the simulator later as the specification
  evolves. Remember these instructions and follow them when you modify the
  code.

Constraints:
- Do not modify `initial_specification.md`;
- Each workload runs in a fresh process and must finish within 10 seconds,
  and all workloads of a turn together within 10 minutes;
- A workload file has at most 100 lines, and its lines are shorter than 300
  characters;
- The simulator must not depend on network access;
- When the specification changes in later turns, behavior changes apply only
  where stated. Everything else must keep working exactly as before.
- The changes of a later turn are given once, in that turn's message, with the
  full new text of every section they change. `initial_specification.md` is
  not updated.

When you are done, make sure the simulator runs with:
`bash run_sim.sh <workload_file>`
