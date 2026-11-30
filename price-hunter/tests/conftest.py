import pytest


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    """Cache + history live in a temp dir so tests never touch (or read) the real ~/.pricehunter."""
    monkeypatch.setenv("PH_HOME", str(tmp_path / "ph"))
