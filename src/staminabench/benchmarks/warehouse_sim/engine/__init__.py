"""Reference simulator for the warehouse_sim benchmark.

This package is the single source of truth for the domain's behaviour. Test generation uses it to compute the
expected outputs, and it is copied verbatim into every ground-truth directory, so it uses only the standard library
and imports its own modules relatively.

The simulator reads the spec in its plain-dict form (WarehouseSpec.to_dict()). Run it as
`python3 -m <package> spec.json workload.txt`.
"""

from .core import Simulator, run_workload  # noqa: F401
