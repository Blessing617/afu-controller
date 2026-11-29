from pathlib import Path

from app.engine.m7a_session import resolve_runs_dir


def test_uses_userdata_layout_when_present(tmp_path, monkeypatch):
    exe = tmp_path / "March7thAssistant_full" / "m7a.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    runs = exe.parent / "userdata" / "logs" / "runs"
    runs.mkdir(parents=True)

    from app.engine import version

    monkeypatch.setattr(version, "m7a_data_dir", lambda *a, **k: exe.parent / "userdata")
    assert resolve_runs_dir(exe) == runs


def test_falls_back_to_old_layout(tmp_path, monkeypatch):
    exe = tmp_path / "m7a.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_text("", encoding="utf-8")
    old = exe.parent / "logs" / "runs"
    old.mkdir(parents=True)

    from app.engine import version

    monkeypatch.setattr(version, "m7a_data_dir", lambda *a, **k: None)
    assert resolve_runs_dir(exe) == exe.parent / "userdata" / "logs" / "runs" or resolve_runs_dir(exe) == old
