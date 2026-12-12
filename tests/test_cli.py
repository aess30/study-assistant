from study_assistant.cli import main


def test_check_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("STUDY_HOME", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    code = main(["check"])
    out = capsys.readouterr().out
    assert code == 0                                   # sample course found in the source checkout
    assert "Claude key (optional)" in out and "keyword search" in out
    assert (tmp_path / "my_courses").is_dir()


def test_serve_bad_folder(capsys):
    assert main(["serve", "--data", "no/such/folder", "--no-browser"]) == 2
    assert "Folder not found" in capsys.readouterr().err
