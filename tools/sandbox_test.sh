#!/usr/bin/env bash
# Offline sandbox test: run serve.py the way the grader does, then check health time, latency, the kit validator,
# a 30-step rollout, the zero shock, determinism and peak RAM.
#
# Usage (from the repo root):  bash tools/sandbox_test.sh
# Host needs: Docker (else the checks run unsandboxed), the dev venv, data/india_climate_train.nc.
#
# Server box = the grader's box (team/PS.md §3):
#   docker run --network none --read-only --tmpfs /tmp --memory 6g --cpus 4 -v repo:/repo:ro python serve.py --port 8000
# With --network none a published port is unreachable, so the checks run in a second "checker" container that
# shares the server's network namespace (it sees localhost:8000 and nothing else). The checker is not limited.
#
# The request inputs are a real 3-day window read on the host from data/ and handed to the checker through a
# temp dir. The data never enters an image or the repo.
set -uo pipefail

IMAGE="${IMAGE:-monsoon-sandbox}"
CHECKER="$IMAGE-checker"
NAME="monsoon-sandbox-$$"
KIT_DIR="${KIT_DIR:-team/kit}"
cd "$(dirname "$0")/.."

if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=.venv/Scripts/python.exe; fi
WORK="$(mktemp -d)"
MOUNT_REPO="$PWD"; MOUNT_WORK="$WORK"     # MOUNT_WORK is also the path host Python sees
if pwd -W >/dev/null 2>&1; then            # Git Bash on Windows: Docker needs Windows paths
  export MSYS_NO_PATHCONV=1
  MOUNT_REPO="$(pwd -W)"; MOUNT_WORK="$(cd "$WORK" && pwd -W)"
fi

MODE="sandboxed"; SERVER_PID=""; SAMPLER_PID=""
cleanup() {
  [ -n "$SAMPLER_PID" ] && kill "$SAMPLER_PID" 2>/dev/null
  [ -n "$SERVER_PID" ] && kill "$SERVER_PID" 2>/dev/null
  docker rm -f "$NAME" >/dev/null 2>&1
  rm -rf "$WORK"
}
trap cleanup EXIT

# ---- 1. a real 3-day window, chosen by rule (no dates in code) -------------------------------------------------
"$PY" - "$MOUNT_WORK/window.npz" <<'EOF' || { echo "FAIL could not build the input window from data/"; exit 1; }
import sys
import numpy as np
try:   # preferred: validation split, the 3 days ending on the wettest day (domain-mean rain)
    from monsoon import data as D
    ds = D.split(D.load(), "val"); arr = D.to_array(ds); times = ds["time"].values
    end = int(np.argmax(arr[2:, 1].mean(axis=(1, 2)))) + 2
    doy = D.doy_sincos(times[end:end + 1])[0]
    rule = "val split, 3 days ending on the wettest day"
except ImportError:   # monsoon/data.py not on main yet: first 3 days of the file
    import pandas as pd, xarray as xr
    ds = xr.open_dataset("data/india_climate_train.nc")
    arr = ds["data"].isel(time=slice(0, 3)).values.astype("f4"); end = 2
    d = pd.Timestamp(ds["time"].values[end]).day_of_year
    doy = np.array([np.sin(2 * np.pi * d / 365), np.cos(2 * np.pi * d / 365)], "f4")
    rule = "first 3 days of the file (monsoon/data.py not available)"
init = arr[end - 2:end + 1].astype("f4")
assert init.shape == (3, 6, 32, 36) and np.isfinite(init).all()
np.savez(sys.argv[1], init=init, doy=np.asarray(doy, "f4"))
print("input window:", rule)
EOF

# ---- 2. the checks (run inside the checker container, or on the host without Docker) --------------------------
cat > "$WORK/check.py" <<'EOF'
import json, os, statistics, subprocess, sys, time, urllib.request
import numpy as np

url, work, kit = sys.argv[1], sys.argv[2], sys.argv[3]
w = np.load(os.path.join(work, "window.npz"))
init, doy = w["init"].tolist(), w["doy"].tolist()
results = {}


def post(path, body=None, timeout=60):
    req = urllib.request.Request(url + path, data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def sim(steps, pert=None):
    t = time.perf_counter()
    out = post("/simulate", {"init_states": init, "doy_sincos": doy, "steps": steps, "perturbation": pert})
    return np.asarray(out["rollout"], dtype=np.float32), (time.perf_counter() - t) * 1000


def report(name, ok, detail=""):
    results[name] = bool(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name:12s} {detail}", flush=True)


# health: the grader waits up to 120 s
t0, ready, model = time.perf_counter(), False, "?"
while time.perf_counter() - t0 < 120 and not ready:
    try:
        h = post("/health", timeout=2)
        ready, model = h.get("status") == "ready", h.get("model_name", "?")
    except Exception:
        time.sleep(0.5)
secs = time.perf_counter() - t0
report("health", ready and secs < 120, f"{secs:.1f} s (limit 120), model_name {model!r}")
if not ready:
    sys.exit(1)

# kit validator
if os.path.isdir(kit):
    env = dict(os.environ, PYTHONPATH=kit)
    p = subprocess.run([sys.executable, "-m", "monsoon_r1.schema_validator", url], env=env,
                       capture_output=True, text=True, timeout=300)
    lines = (p.stdout + p.stderr).strip().splitlines()
    report("validator", p.returncode == 0, lines[-1] if lines else "")
    if p.returncode != 0:
        print("      " + "\n      ".join(lines))
else:
    print(f"SKIP  validator    kit not found at {kit}")

# latency: 5 timed 10-step requests
ms = [sim(10)[1] for _ in range(5)]
report("latency", max(ms) < 5000, f"10 steps: median {statistics.median(ms):.0f} ms, max {max(ms):.0f} ms (limit 5000)")

# 30 steps: shape, finite, rain >= 0
r30, _ = sim(30)
ok = r30.shape == (30, 6, 32, 36) and np.isfinite(r30).all() and (r30[:, 1] >= 0).all()
report("30-step", ok, f"shape {list(r30.shape)}, finite {bool(np.isfinite(r30).all())}, tp min {r30[:, 1].min():.3g}")

# zero shock: null and all-zeros must be identical
a, _ = sim(10, None)
b, _ = sim(10, np.zeros((6, 32, 36), np.float32).tolist())
report("zero-shock", np.array_equal(a, b), f"max |diff| {np.abs(a - b).max():.3g}")

# determinism: the same request twice
c, _ = sim(10, None)
report("determinism", np.array_equal(a, c), f"max |diff| {np.abs(a - c).max():.3g}")

json.dump({"model": model, "health_s": round(secs, 1), "median_ms": round(statistics.median(ms)), "max_ms": round(max(ms)),
           "checks": results}, open(os.path.join(work, "summary.json"), "w"))
sys.exit(0 if all(results.values()) else 1)
EOF

# ---- 3. start the server and run the checks --------------------------------------------------------------------
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  echo "== building $IMAGE (first build downloads CPU torch, takes a few minutes)"
  docker build -q -t "$IMAGE" -f tools/Dockerfile.sandbox tools >/dev/null || { echo "FAIL docker build"; exit 1; }
  printf 'FROM %s\nRUN pip install --no-cache-dir requests\n' "$IMAGE" \
    | docker build -q -t "$CHECKER" - >/dev/null || { echo "FAIL checker build"; exit 1; }
  docker run -d --name "$NAME" --network none --read-only --tmpfs /tmp --memory 6g --memory-swap 6g --cpus 4 \
    -v "$MOUNT_REPO":/repo:ro -w /repo "$IMAGE" python serve.py --port 8000 >/dev/null \
    || { echo "FAIL docker run"; exit 1; }
  # peak RAM: one docker stats sample per second while the server lives
  ( while docker stats --no-stream --format '{{.MemUsage}}' "$NAME" 2>/dev/null | awk '{print $1}' >> "$WORK/ram.txt"; do
      sleep 1; done ) &
  SAMPLER_PID=$!
  docker run --rm --network "container:$NAME" -v "$MOUNT_REPO":/repo:ro -v "$MOUNT_WORK":/work -w /repo \
    "$CHECKER" python /work/check.py http://localhost:8000 /work "/repo/$KIT_DIR"
  RC=$?
  if [ "$(docker inspect -f '{{.State.OOMKilled}}' "$NAME" 2>/dev/null)" = "true" ]; then echo "FAIL  server was OOM-killed"; RC=1; fi
  [ $RC -ne 0 ] && { echo "---- server log (tail)"; docker logs --tail 20 "$NAME" 2>&1; }
else
  MODE="NOT sandboxed"
  echo "== Docker missing or not running: plain host server, no network/RAM limits (NOT sandboxed)"
  "$PY" serve.py --port 8000 >"$WORK/server.log" 2>&1 &
  SERVER_PID=$!
  "$PY" "$MOUNT_WORK/check.py" http://localhost:8000 "$MOUNT_WORK" "$KIT_DIR"
  RC=$?
fi

# ---- 4. peak RAM and summary -------------------------------------------------------------------------------------
PEAK="n/a"
if [ -s "$WORK/ram.txt" ]; then
  PEAK=$(awk '{v=$1+0; u=$1; gsub(/[0-9.]/,"",u);
               m=(u=="GiB")?v*1024:(u=="KiB")?v/1024:(u=="B")?v/1048576:v; if(m>p)p=m}
              END{printf "%.0f MiB", p}' "$WORK/ram.txt")
  PEAK_MIB=${PEAK% MiB}
  if [ "$PEAK_MIB" -lt 6144 ]; then echo "PASS  peak-ram     $PEAK (limit 6144 MiB)"
  else echo "FAIL  peak-ram     $PEAK (limit 6144 MiB)"; RC=1; fi
fi
echo "== RESULT ($MODE): $([ $RC -eq 0 ] && echo 'all checks passed' || echo 'FAILURES above')"
[ -f "$WORK/summary.json" ] && echo "summary: $(cat "$WORK/summary.json") peak_ram: $PEAK"
exit $RC
