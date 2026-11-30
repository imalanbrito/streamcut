import pytest


@pytest.fixture(autouse=True)
def no_real_creator_profile(tmp_path, monkeypatch):
    """Tests never read the creator profile of the machine they run on."""
    monkeypatch.setenv("STREAMCUT_CREATOR", str(tmp_path / "no-creator.json"))
