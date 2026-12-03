"""Load YAML schema files, including the ones in the paper's programmatic dataset.

Those files contain numpy scalar tags that `yaml.safe_load` rejects. This loader reads
them as plain Python values and still rejects every other python tag.
"""

from pathlib import Path
from typing import Any, Dict, Union

import numpy as np
import yaml

_PY = "tag:yaml.org,2002:python/"


class _SchemaLoader(yaml.SafeLoader):
    pass


def _construct_tuple(loader, node):
    return tuple(loader.construct_sequence(node, deep=True))


def _construct_dtype(loader, node):
    if isinstance(node, yaml.MappingNode):
        fields = loader.construct_mapping(node, deep=True)
        dtype = np.dtype(*fields["args"])
        if "state" in fields:
            dtype.__setstate__(fields["state"])
        return dtype
    return np.dtype(*loader.construct_sequence(node, deep=True))


def _construct_scalar(loader, node):
    dtype, raw = loader.construct_sequence(node, deep=True)
    return np.frombuffer(raw, dtype=dtype)[0].item()


_SchemaLoader.add_constructor(_PY + "tuple", _construct_tuple)
_SchemaLoader.add_constructor(_PY + "object/apply:numpy.dtype", _construct_dtype)
# numpy 2 pickles scalars through numpy._core. numpy 1 pickles them through numpy.core.
for _module in ("numpy._core.multiarray", "numpy.core.multiarray"):
    _SchemaLoader.add_constructor(_PY + f"object/apply:{_module}.scalar", _construct_scalar)


def load_schema_yaml(path: Union[str, Path]) -> Dict[str, Any]:
    """Read a schema YAML file into plain Python values."""
    with open(path) as f:
        return yaml.load(f, Loader=_SchemaLoader)
