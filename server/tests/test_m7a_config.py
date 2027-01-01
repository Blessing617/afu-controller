"""三月七完整运行：任务开关写回、旧 id 忽略、启动参数 main。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from app.engine import m7a_config
from app.engine.capability import _m7a_tasks

SAMPLE = """# 三月七配置（样例）
locales: zh_CN
full_run_order: []
borrow_enable: true
power_enable: true  # 清体力
power_plan: []
daily_enable: true
activity_enable: false
reward_enable: true    # 日常领奖
reward_redemption_code_enable: true
fight_enable: false
echo_of_war_enable: false
currencywars_enable: false
weekly_divergent_enable: false
forgottenhall_enable: false
purefiction_enable: false
apocalyptic_enable: false
asset_manager_enable: false
"""


def _path(tmp_path: Path) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(SAMPLE, encoding="utf-8")
    return path


def test_apply_selects_only_groups_and_keeps_rest(tmp_path):
    path = _path(tmp_path)
    msg = m7a_config.apply_switches(path, ["daily_enable", "power_enable"])
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["daily_enable"] is True and data["power_enable"] is True
    for key in (
        "activity_enable", "reward_enable", "fight_enable", "echo_of_war_enable",
        "currencywars_enable", "weekly_divergent_enable", "forgottenhall_enable",
        "purefiction_enable", "apocalyptic_enable", "asset_manager_enable",
    ):
        assert data[key] is False, key
    # 表外键与注释原样保留
    assert data["borrow_enable"] is True
    assert data["reward_redemption_code_enable"] is True
    assert data["full_run_order"] == []
    assert "# 三月七配置（样例）" in path.read_text(encoding="utf-8")
    assert "清体力" in msg
    # 备份是原内容
    backup = tmp_path / "config.yaml.bak-orch"
    assert backup.read_text(encoding="utf-8") == SAMPLE


def test_untouched_lines_are_identical(tmp_path):
    path = _path(tmp_path)
    m7a_config.apply_switches(path, ["daily_enable", "power_enable"])
    before = SAMPLE.splitlines()
    after = path.read_text(encoding="utf-8").splitlines()
    assert len(before) == len(after)
    changed = {
        a.split(":", 1)[0].strip()
        for a, b in zip(before, after)
        if a != b
    }
    # 只允许完整运行总开关变；reward_enable 从 true→false 也是总开关
    all_keys = {k for keys in m7a_config.GROUP_KEYS.values() for k in keys}
    assert changed <= all_keys
    assert "borrow_enable: true" in after
    assert "power_enable: true  # 清体力" in after


def test_multi_key_group_all_switched_together(tmp_path):
    path = _path(tmp_path)
    m7a_config.apply_switches(path, ["forgottenhall_enable"])
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key in ("forgottenhall_enable", "purefiction_enable", "apocalyptic_enable"):
        assert data[key] is True, key
    assert data["daily_enable"] is False
    assert data["asset_manager_enable"] is False


def test_missing_key_refuses_and_leaves_file_untouched(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("daily_enable: true\n", encoding="utf-8")
    with pytest.raises(m7a_config.M7aConfigError):
        m7a_config.apply_switches(path, ["daily_enable"])
    assert path.read_text(encoding="utf-8") == "daily_enable: true\n"
    assert not (tmp_path / "config.yaml.bak-orch").exists()


def test_missing_file_raises_readable_error(tmp_path):
    with pytest.raises(m7a_config.M7aConfigError) as err:
        m7a_config.apply_switches(tmp_path / "nope.yaml", ["daily_enable"])
    assert "找不到三月七配置文件" in str(err.value)


def test_read_switches(tmp_path):
    path = _path(tmp_path)
    current = m7a_config.read_switches(path)
    assert current["daily_enable"] is True
    assert current["power_enable"] is True
    assert current["activity_enable"] is False
    assert current["forgottenhall_enable"] is False


def test_split_ids_separates_legacy_cli_ids():
    valid, legacy = m7a_config.split_ids(["routine", "daily_enable", "power", "main"])
    assert valid == ["daily_enable"]
    assert legacy == ["routine", "power", "main"]


def test_capability_lists_switch_groups_from_config(tmp_path, monkeypatch):
    path = _path(tmp_path)
    monkeypatch.setattr(m7a_config, "config_path", lambda exe: path)
    cap = _m7a_tasks(Path("m7a.exe"))
    assert len(cap.items) == 10
    ids = [i.id for i in cap.items]
    assert "daily_enable" in ids and "forgottenhall_enable" in ids
    by_id = {i.id: i for i in cap.items}
    assert by_id["daily_enable"].enabled is True
    assert by_id["activity_enable"].enabled is False
    assert by_id["forgottenhall_enable"].name == "逐光拾金"


def test_execute_starrocks_writes_switches_then_runs_main(tmp_path, monkeypatch):
    from app.core import tasks as core_tasks
    from app.core.state import TaskRunner, TaskState

    runner = TaskRunner(tmp_path / "runs")
    monkeypatch.setattr(core_tasks, "RUNNER", runner)
    monkeypatch.setattr(core_tasks, "_quiet_other_tools", lambda game: None)
    monkeypatch.setattr(core_tasks, "maybe_auto_cleanup", lambda game, state, log=None: [])

    calls: list[str] = []
    monkeypatch.setattr(m7a_config, "apply_switches", lambda path, ids: calls.append("write") or "已写回")
    monkeypatch.setattr(m7a_config, "config_path", lambda exe: tmp_path / "config.yaml")
    monkeypatch.setattr(
        "app.engine.m7a.run_daily",
        lambda runner, run, exe, tasks=None: calls.append("run") or TaskState.SUCCESS,
    )
    run = runner.try_start("starrail", "星铁·完整运行")
    core_tasks._execute("starrail", run, {"m7a": {"path": "x"}}, ["daily_enable", "power_enable"])
    assert calls == ["write", "run"]
    assert run.tasks == ["daily_enable", "power_enable"]


def test_execute_ignores_legacy_ids_without_touching_config(tmp_path, monkeypatch):
    from app.core import tasks as core_tasks
    from app.core.state import TaskRunner

    runner = TaskRunner(tmp_path / "runs")
    monkeypatch.setattr(core_tasks, "RUNNER", runner)
    monkeypatch.setattr(core_tasks, "_quiet_other_tools", lambda game: None)
    monkeypatch.setattr(core_tasks, "maybe_auto_cleanup", lambda game, state, log=None: [])
    called = {"write": False}
    monkeypatch.setattr(
        m7a_config, "apply_switches", lambda path, ids: called.__setitem__("write", True) or ""
    )
    monkeypatch.setattr("app.engine.m7a.run_daily", lambda runner, run, exe, tasks=None: None)
    run = runner.try_start("starrail", "星铁·完整运行")
    core_tasks._execute("starrail", run, {"m7a": {"path": "x"}}, ["routine"])
    assert called["write"] is False
    assert run.tasks == []
    assert any("已忽略旧子任务 routine" in line for line in run.log_tail)


def test_execute_write_failure_does_not_start_engine(tmp_path, monkeypatch):
    from app.core import tasks as core_tasks
    from app.core.state import TaskRunner, TaskState

    runner = TaskRunner(tmp_path / "runs")
    monkeypatch.setattr(core_tasks, "RUNNER", runner)
    monkeypatch.setattr(core_tasks, "_quiet_other_tools", lambda game: None)
    monkeypatch.setattr(core_tasks, "maybe_auto_cleanup", lambda game, state, log=None: [])

    def boom(path, ids):
        raise m7a_config.M7aConfigError("没有权限读写三月七配置")

    monkeypatch.setattr(m7a_config, "apply_switches", boom)
    monkeypatch.setattr(m7a_config, "config_path", lambda exe: tmp_path / "config.yaml")
    started = {"run": False}
    monkeypatch.setattr(
        "app.engine.m7a.run_daily",
        lambda *a, **k: started.__setitem__("run", True),
    )
    run = runner.try_start("starrail", "星铁·完整运行")
    core_tasks._execute("starrail", run, {"m7a": {"path": "x"}}, ["daily_enable"])
    assert run.state is TaskState.FAILED
    assert "没有权限" in run.error
    assert run.end_source == "exception"
    assert started["run"] is False


def test_m7a_session_starts_main_command(tmp_path, monkeypatch):
    from app.engine import m7a, m7a_session

    exe = tmp_path / "m7a.exe"
    exe.write_bytes(b"")
    runs = tmp_path / "userdata" / "logs" / "runs"
    runs.mkdir(parents=True)
    # 让 resolve_runs_dir 直接用我们造的目录（不调用真实 exe）
    monkeypatch.setattr(m7a_session, "resolve_runs_dir", lambda e: runs)
    monkeypatch.setattr(m7a_session.time, "sleep", lambda s: None)
    captured: list[list[str]] = []

    class FakeProc:
        def __init__(self, cmd, **kwargs):
            captured.append(cmd)
            (runs / "20270101-000000-aaaa.json").write_text(
                json.dumps({"run_id": "20270101-000000-aaaa", "status": "running"}),
                encoding="utf-8",
            )
            (runs / "20270101-000000-aaaa.log").write_text("", encoding="utf-8")

        def poll(self):
            return None

    monkeypatch.setattr(m7a_session.subprocess, "Popen", FakeProc)
    session = m7a_session.M7aSession(exe, m7a.TASK_ID)
    run_id = session.start()
    assert run_id == "20270101-000000-aaaa"
    assert captured[0][:2] == [str(exe), "main"]
    assert m7a.TASK_ID == "main"
