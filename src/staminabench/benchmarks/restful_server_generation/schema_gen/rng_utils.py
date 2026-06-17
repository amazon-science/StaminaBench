"""Utilities for random number generation"""

import numpy as np
from typing import Optional, Union


def ensure_rng(rng: Optional[Union[int, np.random.Generator]] = None) -> np.random.Generator:
    """Convert seed or None to a numpy Generator.

    Args:
        rng: Either an int seed, a numpy Generator, or None

    Returns:
        A numpy Generator instance
    """
    if isinstance(rng, np.random.Generator):
        return rng
    elif isinstance(rng, int):
        return np.random.default_rng(rng)
    elif rng is None:
        return np.random.default_rng()
    else:
        raise TypeError(f"rng must be int, Generator, or None, got {type(rng)}")
