"""tools/repo_scan.py on tiny hand-made repos. Dates and the route string are built at run time, so this file does
not trip the scan itself."""

import numpy as np
import pytest

from tools import repo_scan as R

DATE = "20" + "19-05-01"
ROUTE = "/" + "simu" + "late"


def _write(root, files: dict):
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content) if isinstance(content, bytes) else p.write_text(content)
    return sorted(files)


def test_dates(tmp_path):
    paths = _write(
        tmp_path,
        {
            "eval/a.py": f'd = "{DATE}"\n',
            "eval/b.py": 'ds.sel(time=slice("20' + '18", "20' + '19"))\n',
            "team/notes.md": f"event on {DATE}\n",
            "monsoon/data.py": "SPLITS = {'train': (2005, 2017)}\n",
            "README.md": "Data covers 2005-2021.\n",
        },
    )
    bad = R.check_dates(tmp_path, paths)
    assert len(bad) == 2 and "eval/a.py" in bad[0] and "eval/b.py" in bad[1]


def test_data_files(tmp_path):
    big = np.zeros(300_000, np.float32)  # 1.2 MB
    np.save(tmp_path / "big.npy", big)
    np.save(tmp_path / "arch.npy", np.zeros((401, 2, 32, 36), np.int8))  # 0.9 MB, but a daily archive shape
    paths = _write(
        tmp_path,
        {
            "weights/w.npy": (tmp_path / "big.npy").read_bytes(),
            "eval/big.npy": (tmp_path / "big.npy").read_bytes(),
            "eval/arch.npy": (tmp_path / "arch.npy").read_bytes(),
            "x.nc": b"0",
            "t.csv": b"1," * 60_000,  # 120 kB
        },
    )
    bad = R.check_data_files(tmp_path, paths)
    assert sorted(b.split(":")[0] for b in bad) == [
        "array file over 1 MB outside weights/",
        "climate data file",
        "csv over 100 kB",
        "multi-year daily archive",
    ]


def test_runtime_imports(tmp_path):
    paths = _write(
        tmp_path,
        {
            "serve.py": "import json\nimport numpy as np\nfrom monsoon import helper\n",
            "monsoon/__init__.py": "",
            "monsoon/helper.py": "import socket\nimport tqdm\nfrom fastapi import FastAPI\n",
            "dashboard/app.py": "import requests\n",  # not runtime: ignored here
        },
    )
    bad = R.check_runtime(tmp_path, paths)
    assert bad == [
        "network import 'socket' in runtime file monsoon/helper.py",
        "import 'tqdm' in runtime file monsoon/helper.py is not in the sandbox's allowed list",
    ]


@pytest.mark.skipif(not R.WHEEL.exists(), reason="kit wheel not downloaded")
def test_route_isolation(tmp_path):
    paths = _write(
        tmp_path,
        {
            "dashboard/app.py": f'URL = "http://x{ROUTE}"\n',
            "dashboard/client.py": f'import requests\nfrom bridge import flood\nU = "{ROUTE}"\n',
            "bridge/__init__.py": "",
            "bridge/flood.py": "import plotly\n",
            "eval/client.py": f'import requests\nU = "{ROUTE}"\n',
        },
    )
    bad = R.check_routes(tmp_path, paths, R._kit())
    assert any("route string in dashboard/app.py" in b for b in bad)
    assert any("dashboard/client.py imports local code" in b for b in bad)
    assert any("route closure reaches bridge/flood.py" in b for b in bad)
    assert any("bridge/flood.py mentions a UI/plotting library" in b for b in bad)
    assert [b for b in bad if "eval/client.py" in b and "may contain it" not in b] == []  # the clean client passes
    assert len(bad) == 6
