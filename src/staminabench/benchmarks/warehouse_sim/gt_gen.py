"""Ground truth: a runnable reference simulator for one turn.

The GT dir holds warehouse_sim_engine/ (a verbatim copy of the reference simulator package), spec.json (the turn's
spec) and run_sim.sh, the entry point of the agent contract.
"""

import json
import shutil
from pathlib import Path

from staminabench.benchmarks.warehouse_sim.spec import WarehouseSpec

ENGINE_PACKAGE = Path(__file__).parent / "engine"
GT_PACKAGE = "warehouse_sim_engine"

_RUN_SIM_SH = f'''#!/bin/bash
DIR="$( cd "$( dirname "${{BASH_SOURCE[0]}}" )" && pwd )"
PYTHONPATH="$DIR" exec python3 -m {GT_PACKAGE} "$DIR/spec.json" "$1"
'''


def generate_ground_truth(spec: WarehouseSpec, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    package = output_dir / GT_PACKAGE
    if package.exists():
        shutil.rmtree(package)
    shutil.copytree(ENGINE_PACKAGE, package, ignore=shutil.ignore_patterns("__pycache__"))
    (output_dir / "spec.json").write_text(json.dumps(spec.to_dict(), indent=1))
    run_sh = output_dir / "run_sim.sh"
    run_sh.write_text(_RUN_SIM_SH)
    run_sh.chmod(0o755)
    return output_dir
