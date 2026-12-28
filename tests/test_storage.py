"""Archive: names and leftovers of other file systems. No media."""


def test_check_matches_accented_names_across_normalizations(tmp_path):
    import unicodedata
    from streamcut import storage
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.mkdir(); dst.mkdir()
    name = "01 - Qué le costaba.mp4"
    (src / unicodedata.normalize("NFD", name)).write_bytes(b"x" * 10)     # how macOS lists it
    (dst / unicodedata.normalize("NFC", name)).write_bytes(b"x" * 10)     # how an exFAT disk keeps it
    assert storage.check(str(src), str(dst)) == []


def test_copy_finds_a_file_whose_accents_are_stored_decomposed(tmp_path):
    import unicodedata
    from streamcut import storage
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.mkdir()
    (src / unicodedata.normalize("NFD", "Qué.mp4")).write_bytes(b"x" * 10)
    assert storage.copy(str(src), str(dst)) == 10 and storage.copy(str(src), str(dst)) == 0
    assert storage.check(str(src), str(dst)) == []


def test_rewrite_exports_skips_appledouble_files(tmp_path):
    from streamcut.project import Project
    out = tmp_path / "stream"
    (out / "Final Cut").mkdir(parents=True)
    (out / "Final Cut" / "p.fcpxml").write_text('<a src="file:///old/v.mp4"/>', encoding="utf-8")
    (out / "Final Cut" / "._p.fcpxml").write_bytes(b"\x00\x05\x16\x07\x00\x02\x00\x00Mac OS X        \xb0\xff")
    p = Project.__new__(Project)
    p.out = str(out)
    assert p._rewrite_exports("/old", "/new") == ["Final Cut/p.fcpxml"]
    assert "/new/v.mp4" in (out / "Final Cut" / "p.fcpxml").read_text()
