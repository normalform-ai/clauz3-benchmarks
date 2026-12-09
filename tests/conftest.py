from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_clauz3_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Operator-global clauz3 libraries must never reach a test project."""
    home = tmp_path / "clauz3-home"
    monkeypatch.setenv("CLAUZ3_HOME", str(home))
    return home
