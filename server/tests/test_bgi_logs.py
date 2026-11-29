from datetime import date
from pathlib import Path

from app.engine.bgi import _active_log, _dated, _log_candidates


def _touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")
    return path


def test_prefers_dated_file(tmp_path):
    exe = tmp_path / "BetterGI.exe"
    exe.write_text("", encoding="utf-8")
    dated = _touch(tmp_path / "log" / f"better-genshin-impact{date.today():%Y%m%d}.log")
    _touch(tmp_path / "log" / "better-genshin-impact.log")
    assert _active_log(exe) == dated


def test_falls_back_to_rolling_file(tmp_path):
    exe = tmp_path / "BetterGI.exe"
    exe.write_text("", encoding="utf-8")
    rolling = _touch(tmp_path / "log" / "better-genshin-impact.log")
    assert _active_log(exe) == rolling


def test_no_file_yet_returns_dated_candidate(tmp_path):
    exe = tmp_path / "BetterGI.exe"
    exe.write_text("", encoding="utf-8")
    (tmp_path / "log").mkdir()
    assert _active_log(exe) == _log_candidates(exe)[0]


def test_dated_parsing():
    assert _dated(Path("better-genshin-impact20261129.log")) == "20261129"
    assert _dated(Path("better-genshin-impact.log")) == ""
