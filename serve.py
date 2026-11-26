"""HTTP server for the grader: POST /health, POST /simulate (team/PS.md §3, team/CONTRACT.md §4).

Usage: python serve.py --port 8000
Offline, CPU only. Reads only weights/. The model is loaded before the server starts listening.
"""

import argparse
import base64
import binascii
import math
import time

import numpy as np
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from monsoon import rollout
from monsoon.grid import NC, NLAT, NLON

N_IN = 3  # input days, fixed by the API
SHAPE_INIT, SHAPE_PERT, MAX_STEPS = (N_IN, NC, NLAT, NLON), (NC, NLAT, NLON), 100

app = FastAPI()


def _bad(msg: str) -> JSONResponse:
    return JSONResponse({"error": msg}, status_code=422)


def _array(value, shape, name):
    """Nested lists (the canonical wire format) or the kit's tolerated {"b64", "shape"} little-endian float32 form."""
    try:
        if isinstance(value, dict):
            raw = base64.b64decode(value["b64"], validate=True)
            if list(value["shape"]) != list(shape) or len(raw) != 4 * int(np.prod(shape)):
                raise ValueError(f"{name}: b64 shape/length mismatch, expected {list(shape)}")
            a = np.frombuffer(raw, dtype="<f4").reshape(shape).astype(np.float32)
        else:
            a = np.asarray(value, dtype=np.float32)
    except (TypeError, KeyError, binascii.Error):
        raise ValueError(f"{name}: not a numeric nested list or b64 array") from None
    if a.shape != shape:
        raise ValueError(f"{name}: shape {list(a.shape)}, expected {list(shape)}")
    if not np.isfinite(a).all():
        raise ValueError(f"{name}: contains NaN or Inf")
    return a


@app.post("/health")  # the kit's client uses POST
@app.get("/health")  # also answers a GET, for a check by hand (curl, a browser)
async def health():
    return {"status": "ready", "model_name": rollout.MODEL_NAME}


@app.post("/simulate")
async def simulate(request: Request):
    try:
        body = await request.json()
        init = _array(body.get("init_states"), SHAPE_INIT, "init_states")
        doy = _array(body.get("doy_sincos"), (2,), "doy_sincos")
        steps = body.get("steps")
        if (
            isinstance(steps, bool)
            or not isinstance(steps, (int, float))
            or steps != math.floor(steps)
            or not 1 <= steps <= MAX_STEPS
        ):
            raise ValueError(f"steps: integer 1..{MAX_STEPS} required")
        pert = body.get("perturbation")
        pert = None if pert is None else _array(pert, SHAPE_PERT, "perturbation")
    except ValueError as e:
        return _bad(str(e))
    except Exception:
        return _bad("body must be JSON with init_states, doy_sincos, steps, perturbation")
    t0 = time.perf_counter()
    out = rollout.simulate(init, doy, int(steps), pert)
    ms = (time.perf_counter() - t0) * 1000.0
    return {"rollout": out.tolist(), "inference_ms": round(ms, 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="0.0.0.0")
    a = ap.parse_args()
    rollout.load("weights")
    rollout.simulate(np.zeros(SHAPE_INIT, np.float32), np.zeros(2, np.float32), 1)  # warm-up
    uvicorn.run(app, host=a.host, port=a.port, workers=1, log_level="warning")


if __name__ == "__main__":
    main()
