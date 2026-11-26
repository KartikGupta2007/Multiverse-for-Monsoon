"""The dashboard's only link to the model: HTTP POST to serve.py (team/CONTRACT.md sections 4 and 5).

Route isolation (D11): this is the only dashboard file that names the model route. It imports only the standard
library, requests and numpy, never a local module, plotting code, impact/ or bridge/.
"""

import numpy as np
import requests


def health(url: str, timeout: float = 10.0) -> dict:
    r = requests.post(f"{url}/health", timeout=timeout)
    r.raise_for_status()
    return r.json()


def simulate(url: str, init_states, doy_sincos, steps: int, perturbation=None, timeout: float = 60.0):
    """Returns (rollout float32 [steps, 6, 32, 36], inference_ms) from one live call."""
    body = {
        "init_states": np.asarray(init_states, np.float32).tolist(),
        "doy_sincos": np.asarray(doy_sincos, np.float32).tolist(),
        "steps": int(steps),
        "perturbation": None if perturbation is None else np.asarray(perturbation, np.float32).tolist(),
    }
    r = requests.post(f"{url}/simulate", json=body, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError(f"server answered {r.status_code}: {r.text[:300]}")
    out = r.json()
    return np.asarray(out["rollout"], np.float32), float(out["inference_ms"])
