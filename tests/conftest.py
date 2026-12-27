import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tests.helpers import Env  # noqa: E402
from vaultmove.core.reclaim import scanner_path  # noqa: E402

REAL_SCANNER = scanner_path()


@pytest.fixture
def env(tmp_path):
    return Env(str(tmp_path))


@pytest.fixture(params=["python", "rust"])
def walker(request, monkeypatch, no_real_cleanup):
    """Runs a test once per way of reading folders."""
    from vaultmove.core import reclaim
    if request.param == "rust":
        if REAL_SCANNER is None:
            pytest.skip("scanner not built: cargo build --release --manifest-path scanner/Cargo.toml")
        monkeypatch.setattr(reclaim, "scanner_path", lambda: REAL_SCANNER)
    return request.param


@pytest.fixture(autouse=True)
def no_real_cleanup(monkeypatch, tmp_path):
    """The weekly scan must never read (or clean) the real AppData during tests."""
    from vaultmove.core import cleanup, reclaim
    monkeypatch.setattr(reclaim, "scanner_path", lambda: None)
    # Cleaning is limited to the Windows drive. CI keeps the test folders on another one.
    real_clean = reclaim.clean

    def clean(*args, **kw):
        kw.setdefault("drive", os.path.splitdrive(str(tmp_path))[0] + "\\")
        return real_clean(*args, **kw)
    monkeypatch.setattr(reclaim, "clean", clean)
    monkeypatch.setattr(cleanup, "scan_due", lambda cfg, now=None: False)
    real = {n: getattr(cleanup, n) for n in ("scan", "clean")}
    fake = str(tmp_path / "FakeLocal")
    os.makedirs(fake)

    def wrap(fn):
        def run(*a, **kw):
            kw.setdefault("local", fake)
            if fn is real["scan"]:
                kw.setdefault("roaming", fake)
            return fn(*a, **kw)
        return run

    for n, fn in real.items():
        monkeypatch.setattr(cleanup, n, wrap(fn))


def pytest_collection_modifyitems(config, items):
    if os.environ.get("VAULTMOVE_PERF") != "1":
        skip = pytest.mark.skip(reason="set VAULTMOVE_PERF=1 to run the 200k-file performance test")
        for item in items:
            if "perf" in item.keywords:
                item.add_marker(skip)
