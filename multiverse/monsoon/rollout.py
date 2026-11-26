"""The one entry point everyone calls: load() once, then simulate(). Physical units in and out.

Stub: persistence (repeat the last input day). The signature is final (team/CONTRACT.md §3); the model replaces the body.
"""
from pathlib import Path

import numpy as np

MODEL_NAME = "persistence-stub"


def load(weights_dir: str | Path = "weights") -> None:
    """Load the model once. Idempotent."""


def simulate(init_states, doy_sincos, steps: int, perturbation=None) -> np.ndarray:
    """init_states [3, 6, 32, 36], doy_sincos [2] (last input day), perturbation [6, 32, 36] or None.

    Returns float32 [steps, 6, 32, 36]. Deterministic; None and all-zeros perturbation give identical output.
    """
    x = np.asarray(init_states, dtype=np.float32)
    last = x[-1].copy()
    if perturbation is not None:
        p = np.asarray(perturbation, dtype=np.float32)
        if np.any(p):  # skip exact zeros so a zero shock is bit-identical (no -0.0 + 0.0 sign flips)
            last = last + p
    last[1] = np.maximum(last[1], 0.0)  # rain never negative
    return np.repeat(last[None], int(steps), axis=0)
