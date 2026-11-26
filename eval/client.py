"""HTTP target for the local grader. This is the only eval file that names the server route, and it imports no local
module: the grader's repo scan reads every file that names the route, plus all of its local imports (issue #35)."""

import time

import numpy as np
import requests


def http_target(url: str, wait_s: float = 120.0):
    """(simulate function, model name) for a running server. Waits for /health like the grader (every 2 s, 120 s)."""
    url = url.rstrip("/")
    t0 = time.time()
    while True:
        try:
            js = requests.post(url + "/health", timeout=10).json()
            if js.get("status") == "ready":
                break
        except (requests.RequestException, ValueError):
            pass
        if time.time() - t0 > wait_s:
            raise SystemExit(f"{url}/health not ready after {wait_s:.0f} s")
        time.sleep(2)

    def simulate(init_states, doy_sincos, steps, perturbation=None):
        body = {
            "init_states": np.asarray(init_states, np.float32).tolist(),
            "doy_sincos": [float(x) for x in doy_sincos],
            "steps": int(steps),
            "perturbation": None if perturbation is None else np.asarray(perturbation, np.float32).tolist(),
        }
        r = requests.post(url + "/simulate", json=body, timeout=60)
        r.raise_for_status()
        return np.asarray(r.json()["rollout"], np.float32)

    return simulate, js.get("model_name", url)


def post_raw(url: str, body: dict) -> requests.Response:
    """One raw request to the server's forecast route (eval.stress API checks: odd and bad inputs)."""
    return requests.post(url.rstrip("/") + "/simulate", json=body, timeout=60)
