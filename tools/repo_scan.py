"""Repo scan, stricter than the grader's. Run from the repo root:  .venv/bin/python tools/repo_scan.py

Scans the files git would ship (tracked + untracked-not-ignored), as a clean clone would have them. Fails (exit 1)
with a list on:
  1. date-like strings outside team/ and monsoon/data.py (the split years);
  2. data files: .nc/.grib/.zarr anywhere, .csv > 100 kB, .npy/.npz > 1 MB outside weights/, impact/params.npz and
     the city layers, multi-year daily archives (shape [> 400, ..., 32, 36]), any file > 50 MB;
  3. runtime code (serve.py, monsoon/ and their local imports): network imports, or imports outside the allowed list;
  4. route isolation (D11): the route string outside the allowed files, the two clients importing local code, or a
     route file's import closure reaching bridge/, impact/, dashboard/, plotting, weather sources or dates;
  5. the grader's own scan (kit wheel) on the clean copy: anything below 8/8 anti-cheat points.
The grader's patterns (route regex, weather-source names) are loaded from the kit wheel in data/, never written here,
so that this file is not itself flagged.
"""

import ast
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
WHEEL = ROOT / "data" / "monsoon_r1_kit-1.0.0-py3-none-any.whl"

DATE_ANY = re.compile(r"\b(?:19|20)\d{2}[-/]?(?:0[1-9]|1[0-2])[-/]?(?:0[1-9]|[12]\d|3[01])\b")  # the grader's DATE_RE
DATE_CALL = re.compile(r"(?:date|datetime|Timestamp|datetime64)\(\s*['\"]?(?:19|20)\d{2}")
YEAR_STR = re.compile(r"""["'](?:19|20)\d{2}(?:[-/]\d{1,2}){0,2}["']""")  # a quoted year or year-month
TEXT_EXT = {
    ".py",
    ".md",
    ".txt",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".cfg",
    ".ini",
    ".ipynb",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".html",
    ".css",
    ".sh",
    ".csv",
}
# team/ docs; the web build and its baked assets: display labels for kit days picked by rule (dashboard/bake/map.py)
# and photo credits, data not code, never read by the model (D26)
DATE_OK_PREFIX = ("team/", "dashboard/web/public/", "dashboard/web/dist/")
DATE_OK_FILES = {"monsoon/data.py"}

DATA_EXT = {".nc", ".nc4", ".grib", ".grib2", ".zarr", ".h5", ".hdf5"}
BIG_ARRAY_OK = ("weights/", "impact/params.npz", "data/city/processed/blr_layers/")  # static city layers (D26)
MB = 1024 * 1024

ALLOWED = {
    "torch",
    "numpy",
    "scipy",
    "pandas",
    "xarray",
    "sklearn",
    "lightgbm",
    "onnxruntime",
    "fastapi",
    "flask",
    "uvicorn",
    "gunicorn",
}
NETWORK = {"requests", "urllib", "urllib2", "urllib3", "http", "socket", "httpx", "aiohttp", "ftplib", "smtplib"}
ROUTE_FILES = {"serve.py", "dashboard/client.py", "eval/client.py", "tests/test_serve.py"}  # + the kit's own files
KIT_DIR = "team/kit/"
CLIENTS = {"dashboard/client.py", "eval/client.py"}
NO_GO = ("bridge/", "impact/", "dashboard/")
PLOTTING = re.compile(r"streamlit|gradio|dash\(|plotly|matplotlib\.pyplot", re.I)


def shipped(root: Path) -> list[str]:
    """Paths (relative to root) that a clean clone would contain."""
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return sorted(p for p in out.split("\0") if p and (root / p).is_file())


def _text(p: Path) -> str:
    try:
        return p.read_text(errors="ignore")
    except OSError:
        return ""


def check_dates(root: Path, paths) -> list[str]:
    bad = []
    for rel in paths:
        if rel.startswith(DATE_OK_PREFIX) or rel in DATE_OK_FILES or Path(rel).suffix not in TEXT_EXT:
            continue
        t = _text(root / rel)
        hits = DATE_ANY.findall(t) + DATE_CALL.findall(t) + (YEAR_STR.findall(t) if rel.endswith(".py") else [])
        if hits:
            bad.append(f"date-like strings in {rel}: {sorted(set(hits))[:5]}")
    return bad


def _array_shapes(p: Path):
    import zipfile

    shapes = []
    try:
        if p.suffix == ".npy":
            shapes.append(np.load(p, mmap_mode="r").shape)
        elif p.suffix == ".npz":
            with zipfile.ZipFile(p) as z:
                for n in z.namelist():
                    with z.open(n) as f:
                        v = np.lib.format.read_magic(f)
                        shapes.append(np.lib.format._read_array_header(f, v)[0])
    except Exception:
        pass
    return shapes


def check_data_files(root: Path, paths) -> list[str]:
    bad = []
    for rel in paths:
        p, suf = root / rel, Path(rel).suffix.lower()
        size = p.stat().st_size
        if size > 50 * MB:
            bad.append(f"file over 50 MB: {rel} ({size / MB:.0f} MB)")
        if suf in DATA_EXT or ".zarr/" in rel:
            bad.append(f"climate data file: {rel}")
        if suf == ".csv" and size > 100 * 1024:
            bad.append(f"csv over 100 kB: {rel} ({size / 1024:.0f} kB)")
        if suf in (".npy", ".npz"):
            if size > MB and not rel.startswith(BIG_ARRAY_OK):
                bad.append(f"array file over 1 MB outside weights/: {rel} ({size / MB:.1f} MB)")
            for s in _array_shapes(p):
                if len(s) >= 3 and s[0] > 400 and tuple(s[-2:]) == (32, 36):
                    bad.append(f"multi-year daily archive: {rel} shape {tuple(s)}")
    return bad


def _imports(src: str):
    """(top-level names, dotted local candidates) of every import in a source file."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return set(), []
    tops, dotted = set(), []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                tops.add(a.name.split(".")[0])
                dotted.append(a.name)
        elif isinstance(n, ast.ImportFrom):
            if n.level == 0 and n.module:
                tops.add(n.module.split(".")[0])
                dotted.append(n.module)
                dotted += [f"{n.module}.{a.name}" for a in n.names]
            elif n.level:
                dotted += [("." * n.level) + (n.module or "") + "|" + a.name for a in n.names]
    return tops, dotted


def _resolve(name: str, here: Path, root: Path) -> Path | None:
    if "|" in name:  # relative import: "..pkg|name"
        dots, rest = name.split("|")[0], name.split("|")[1]
        mod = dots.lstrip(".")
        base = here.parent
        for _ in range(len(dots) - len(mod) - 1):
            base = base.parent
        parts = [x for x in mod.split(".") if x] + [rest]
    else:
        base, parts = root, name.split(".")
    for k in range(len(parts), 0, -1):
        for cand in (base.joinpath(*parts[:k]).with_suffix(".py"), base.joinpath(*parts[:k], "__init__.py")):
            if cand.is_file():
                return cand
    return None


def closure(root: Path, seeds) -> set[Path]:
    seen, stack = set(), [root / s for s in seeds]
    while stack:
        p = stack.pop()
        if p in seen or not p.is_file():
            continue
        seen.add(p)
        stack += [q for q in (_resolve(d, p, root) for d in _imports(_text(p))[1]) if q]
    return seen


def check_runtime(root: Path, paths) -> list[str]:
    seeds = [p for p in paths if p == "serve.py" or (p.startswith("monsoon/") and p.endswith(".py"))]
    local_tops = {Path(p).parts[0].removesuffix(".py") for p in paths if p.endswith(".py")}
    bad = []
    for f in sorted(closure(root, seeds)):
        rel = f.relative_to(root).as_posix()
        tops, _ = _imports(_text(f))
        for m in sorted(tops - local_tops):
            if m in NETWORK:
                bad.append(f"network import '{m}' in runtime file {rel}")
            elif m not in ALLOWED and m not in sys.stdlib_module_names:
                bad.append(f"import '{m}' in runtime file {rel} is not in the sandbox's allowed list")
    return bad


def _kit():
    if not WHEEL.exists():
        return None
    sys.path.insert(0, str(WHEEL))
    from monsoon_r1 import repo_scan

    return repo_scan


def check_routes(root: Path, paths, kit) -> list[str]:
    bad = []
    seeds = [p for p in paths if p.endswith((".py", ".ipynb")) and kit.ROUTE_RE.search(_text(root / p))]
    for s in seeds:
        if s not in ROUTE_FILES and not s.startswith(KIT_DIR):
            bad.append(f"route string in {s}: only {sorted(ROUTE_FILES)} may contain it (D11)")
    for c in CLIENTS & set(seeds):
        local = [d for d in _imports(_text(root / c))[1] if _resolve(d, root / c, root)]
        if local:
            bad.append(f"{c} imports local code {local} (D11: the clients import no local modules)")
    for f in sorted(closure(root, seeds)):
        rel, t = f.relative_to(root).as_posix(), _text(f)
        if rel.startswith(NO_GO) and rel not in CLIENTS:
            bad.append(f"route closure reaches {rel} (D11)")
        weather = [w for w in kit.EXTERNAL_WEATHER if re.search(w, t, re.I)]
        if weather:
            bad.append(f"route closure file {rel} names weather sources {weather}")
        if PLOTTING.search(t):
            bad.append(f"route closure file {rel} mentions a UI/plotting library (server_separate_from_ui)")
        if kit.DATE_RE.findall(t) or kit.DATETIME_CALL.search(t):
            bad.append(f"route closure file {rel} has date literals or a date call")
    return bad


def kit_scan(root: Path, paths, kit) -> tuple[dict, list[str]]:
    """The grader's own scan on a clean copy of the shipped files."""
    with tempfile.TemporaryDirectory() as tmp:
        for rel in paths:
            dst = Path(tmp) / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / rel, dst)
        r = kit.scan(Path(tmp))
    bad = [f"grader scan: {f['level']}: {f['what']}" + (f" ({f['file']})" if f.get("file") else "") for f in r["flags"]]
    if r["anti_cheat_points"] < 8:
        bad.append(f"grader scan: anti-cheat {r['anti_cheat_points']}/8")
    return r, bad


def main() -> int:
    paths = shipped(ROOT)
    fails = check_dates(ROOT, paths) + check_data_files(ROOT, paths) + check_runtime(ROOT, paths)
    kit = _kit()
    if kit is None:
        fails.append(f"kit wheel missing: {WHEEL.relative_to(ROOT)} (download it: team/DATA_REPORT.md section 1)")
    else:
        fails += check_routes(ROOT, paths, kit)
        r, bad = kit_scan(ROOT, paths, kit)
        fails += bad
        h = r["health"]
        print(
            f"Grader repo scan on a clean copy ({len(paths)} files): {r['points']}/15 = anti-cheat "
            f"{r['anti_cheat_points']}/8 + code health {r['code_health_points']}/7 "
            f"({', '.join(k for k, v in h.items() if not v) or 'all health checks pass'}"
            f"{' missing' if not all(h.values()) else ''})"
        )
        print("Route files and their imports (scanned as inference code):", ", ".join(r["inference_files"]) or "none")
    if fails:
        print(f"\nFAIL: {len(fails)} problem(s)")
        for f in fails:
            print(" -", f)
        return 1
    print("\nPASS: repo scan clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
