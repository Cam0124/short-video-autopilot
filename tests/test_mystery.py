from autopilot import island


def test_local_file_replaces_saved_mystery(tmp_path, monkeypatch):
    f = tmp_path / "m.md"
    f.write_text("new mystery\n")
    monkeypatch.setenv("ISLAND_MYSTERY_FILE", str(f))
    assert island._pick_mystery({"mystery": "old mystery"}) == ("new mystery", "new mystery")


def test_same_file_is_not_saved_again(tmp_path, monkeypatch):
    f = tmp_path / "m.md"
    f.write_text("old mystery")
    monkeypatch.setenv("ISLAND_MYSTERY_FILE", str(f))
    assert island._pick_mystery({"mystery": "old mystery"}) == ("old mystery", "")


def test_saved_mystery_without_file(monkeypatch):
    monkeypatch.delenv("ISLAND_MYSTERY_FILE", raising=False)
    assert island._pick_mystery({"mystery": "old mystery"}) == ("old mystery", "")
    assert island._pick_mystery({}) == ("", "")
