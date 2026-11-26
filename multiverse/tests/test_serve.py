import numpy as np
import pytest
from fastapi.testclient import TestClient

import serve


@pytest.fixture(scope="module")
def client():
    return TestClient(serve.app)


def _init():
    x = np.zeros((3, 6, 32, 36), np.float32)
    x[:, 0] = 300.0          # t2m K
    x[-1, 1] = 5.0           # tp mm/day on the last day
    x[:, 4] = 100000.0       # msl Pa
    return x


def _req(steps=10, pert=None):
    return {"init_states": _init().tolist(), "doy_sincos": [0.42, -0.91], "steps": steps,
            "perturbation": None if pert is None else pert.tolist()}


def test_health(client):
    r = client.post("/health")
    assert r.status_code == 200 and r.json()["status"] == "ready"


def test_simulate_shape_and_values(client):
    r = client.post("/simulate", json=_req(10))
    assert r.status_code == 200
    out = np.asarray(r.json()["rollout"])
    assert out.shape == (10, 6, 32, 36)
    assert np.isfinite(out).all() and (out[:, 1] >= 0).all()
    assert r.json()["inference_ms"] >= 0


def test_zero_perturbation_identical_to_null(client):
    a = client.post("/simulate", json=_req(5)).json()["rollout"]
    b = client.post("/simulate", json=_req(5, np.zeros((6, 32, 36), np.float32))).json()["rollout"]
    assert a == b


def test_negative_rain_shock_clamped(client):
    p = np.zeros((6, 32, 36), np.float32)
    p[1] = -50.0  # removes more rain than there is
    out = np.asarray(client.post("/simulate", json=_req(3, p)).json()["rollout"])
    assert (out[:, 1] >= 0).all()


@pytest.mark.parametrize("bad", [
    {"init_states": [[1.0]], "doy_sincos": [0, 1], "steps": 10, "perturbation": None},
    {**_req(), "steps": 0},
    {**_req(), "steps": 2.5},
    {**_req(), "steps": True},
    {**_req(), "doy_sincos": [0.1]},
    {**_req(), "perturbation": [[0.0]]},
])
def test_bad_input_422(client, bad):
    assert client.post("/simulate", json=bad).status_code == 422


def test_nan_rejected(client):
    body = _req()
    body["init_states"][0][0][0][0] = float("nan")
    r = client.post("/simulate", content=__import__("json").dumps(body), headers={"content-type": "application/json"})
    assert r.status_code == 422
