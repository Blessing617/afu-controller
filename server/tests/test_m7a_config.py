"""三月七完整运行：逐项任务开关写回、空选择全关、旧 id 忽略、启动参数 main。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from app.engine import m7a_config
from app.engine.capability import _m7a_tasks

_EXTRA = """# 三月七配置（样例）
locales: zh_CN
full_run_order: []
borrow_character_enable: false   # 表外开关，不能被改
reward_redemption_code_enable_comment_marker: keep
"""


def _sample() -> str:
    # 初始值故意有真有假，验证写回能同时处理 true→false 与 false→true
    text = _EXTRA
    for i, key in enumerate(m7a_config.SWITCH_KEYS):
        value = "true" if i % 3 == 0 else "false"
        text += f"{key}: {value}  # {key} 注释\n"
    return text


def _path(tmp_path: Path) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(_sample(), encoding="utf-8")
    return path


def test_catalog_covers_full_run_steps():
    names = {name for _k, name, _p, _n in m7a_config.ITEMS}
    for expected in (
        "清体力", "查询支援实训（使用支援角色）", "培养目标（读取培养目标）",
        "历战余响", "每周遗器清理（每周清理遗器）", "每日实训",
        "活动", "日常领奖", "日常领奖 · 兑换码", "锄大地",
        "货币战争积分奖励", "差分宇宙积分奖励", "模拟宇宙 / 差分宇宙固定次数",
        "混沌回忆", "虚构叙事", "末日幻影", "资产管理",
        "资产管理 · 合成自塑尘脂", "资产管理 · 余烬兑换 · 星轨专票",
        "资产管理 · 三星光锥叠加",
    ):
        assert expected in names, expected
    assert len(m7a_config.SWITCH_KEYS) == len(set(m7a_config.SWITCH_KEYS)) == 35
    assert set(m7a_config.GROUP_OF) == set(m7a_config.SWITCH_KEYS)
    assert list(dict.fromkeys(m7a_config.GROUP_OF.values())) == [
        "清体力及准备", "每日实训", "活动", "日常领奖", "玩法", "资产管理"
    ]


def test_apply_only_selected_and_turn_everything_else_off(tmp_path):
    path = _path(tmp_path)
    msg = m7a_config.apply_switches(path, ["power_enable"])
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["power_enable"] is True
    for key in m7a_config.SWITCH_KEYS:
        if key != "power_enable":
            assert data[key] is False, key
    # 表外键与注释原样保留
    assert data["borrow_character_enable"] is False
    assert data["full_run_order"] == []
    assert "# 表外开关，不能被改" in path.read_text(encoding="utf-8")
    assert "原配置备份为 config.yaml.bak-orch" in msg
    assert (tmp_path / "config.yaml.bak-orch").read_text(encoding="utf-8") == _sample()


def test_child_selected_auto_enables_parent(tmp_path):
    path = _path(tmp_path)
    m7a_config.apply_switches(path, ["borrow_enable", "reward_redemption_code_enable"])
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["borrow_enable"] is True
    assert data["power_enable"] is True  # 查询支援实训依赖清体力总开关
    assert data["reward_redemption_code_enable"] is True
    assert data["reward_enable"] is True  # 兑换码依赖奖励领取总开关
    assert data["build_target_enable"] is False
    assert data["reward_mail_enable"] is False


def test_activity_sub_items_stay_independent(tmp_path):
    path = _path(tmp_path)
    m7a_config.apply_switches(path, ["activity_dailycheckin_enable"])
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["activity_enable"] is True
    assert data["activity_dailycheckin_enable"] is True
    assert data["activity_gardenofplenty_enable"] is False
    assert data["activity_realmofthestrange_enable"] is False
    assert data["activity_planarfissure_enable"] is False


def test_empty_selection_turns_everything_off(tmp_path):
    path = _path(tmp_path)
    m7a_config.apply_switches(path, [])
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert all(data[key] is False for key in m7a_config.SWITCH_KEYS)
    desired = m7a_config.desired_values([])
    assert not any(desired.values())


def test_untouched_lines_are_byte_identical(tmp_path):
    path = _path(tmp_path)
    before = path.read_text(encoding="utf-8").splitlines()
    m7a_config.apply_switches(path, ["daily_enable", "activity_dailycheckin_enable"])
    after = path.read_text(encoding="utf-8").splitlines()
    assert len(before) == len(after)
    changed = {
        a.split(":", 1)[0].strip() for a, b in zip(before, after) if a != b
    }
    assert changed <= set(m7a_config.SWITCH_KEYS)
    assert "borrow_character_enable: false   # 表外开关，不能被改" in after
    assert "# 三月七配置（样例）" in after


def test_missing_key_refuses_and_leaves_file_untouched(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("power_enable: true\n", encoding="utf-8")
    with pytest.raises(m7a_config.M7aConfigError):
        m7a_config.apply_switches(path, ["power_enable"])
    assert path.read_text(encoding="utf-8") == "power_enable: true\n"
    assert not (tmp_path / "config.yaml.bak-orch").exists()


def test_missing_file_raises_readable_error(tmp_path):
    with pytest.raises(m7a_config.M7aConfigError) as err:
        m7a_config.apply_switches(tmp_path / "nope.yaml", ["power_enable"])
    assert "找不到三月七配置文件" in str(err.value)


def test_read_switches(tmp_path):
    path = _path(tmp_path)
    current = m7a_config.read_switches(path)
    assert set(current) == set(m7a_config.SWITCH_KEYS)
    assert current["power_enable"] is True  # i=0
    assert current["borrow_enable"] is False  # i=1


def test_split_ids_separates_legacy_cli_ids():
    valid, legacy = m7a_config.split_ids(["routine", "power_enable", "power", "main"])
    assert valid == ["power_enable"]
    assert legacy == ["routine", "power", "main"]


def test_capability_lists_every_switch_from_config(tmp_path, monkeypatch):
    path = _path(tmp_path)
    monkeypatch.setattr(m7a_config, "config_path", lambda exe: path)
    cap = _m7a_tasks(Path("m7a.exe"))
    assert len(cap.items) == 35
    by_id = {i.id: i for i in cap.items}
    assert by_id["power_enable"].enabled is True
    assert by_id["borrow_enable"].enabled is False
    assert by_id["reward_redemption_code_enable"].name == "日常领奖 · 兑换码"
    assert "清体力" in by_id["echo_of_war_enable"].note


def test_execute_starrocks_writes_switches_then_runs_main(tmp_path, monkeypatch):
    from app.core import tasks as core_tasks
    from app.core.state import TaskRunner, TaskState

    runner = TaskRunner(tmp_path / "runs")
    monkeypatch.setattr(core_tasks, "RUNNER", runner)
    monkeypatch.setattr(core_tasks, "_quiet_other_tools", lambda game: None)
    monkeypatch.setattr(core_tasks, "maybe_auto_cleanup", lambda game, state, log=None: [])

    calls: list = []
    monkeypatch.setattr(
        m7a_config, "apply_switches",
        lambda path, ids: calls.append(("write", list(ids))) or "已写回",
    )
    monkeypatch.setattr(m7a_config, "config_path", lambda exe: tmp_path / "config.yaml")
    monkeypatch.setattr(
        "app.engine.m7a.run_daily",
        lambda runner, run, exe, tasks=None: calls.append(("run",)) or TaskState.SUCCESS,
    )
    run = runner.try_start("starrail", "星铁·完整运行")
    core_tasks._execute("starrail", run, {"m7a": {"path": "x"}}, ["daily_enable", "power_enable"])
    assert calls == [("write", ["daily_enable", "power_enable"]), ("run",)]
    assert run.tasks == ["daily_enable", "power_enable"]


def test_start_single_with_no_tasks_turns_all_off_and_refuses(tmp_path, monkeypatch):
    from app.core import tasks as core_tasks
    from app.core.state import TaskRunner

    runner = TaskRunner(tmp_path / "runs")
    monkeypatch.setattr(core_tasks, "RUNNER", runner)
    monkeypatch.setattr(core_tasks, "precheck", lambda game: {"m7a": {"path": "x"}})
    monkeypatch.setattr(m7a_config, "config_path", lambda exe: tmp_path / "c.yaml")
    calls: list = []
    monkeypatch.setattr(
        m7a_config, "apply_switches", lambda path, ids: calls.append(list(ids)) or "关完"
    )

    with pytest.raises(core_tasks.PrecheckError) as err:
        core_tasks.start_single("starrail", tasks=[])
    assert err.value.error == "no_tasks"
    assert calls == [[]]
    assert runner.current() is None, "没有任务在跑，也不应该创建任务记录"


def test_start_single_ignores_legacy_routine_and_refuses(tmp_path, monkeypatch):
    from app.core import tasks as core_tasks
    from app.core.state import TaskRunner

    runner = TaskRunner(tmp_path / "runs")
    monkeypatch.setattr(core_tasks, "RUNNER", runner)
    monkeypatch.setattr(core_tasks, "precheck", lambda game: {"m7a": {"path": "x"}})
    monkeypatch.setattr(m7a_config, "config_path", lambda exe: tmp_path / "c.yaml")
    calls: list = []
    monkeypatch.setattr(
        m7a_config, "apply_switches", lambda path, ids: calls.append(list(ids)) or "关完"
    )
    with pytest.raises(core_tasks.PrecheckError) as err:
        core_tasks.start_single("starrail", tasks=["routine"])
    text = str(err.value)
    assert "routine" in text and "已忽略" in text and "没有勾选" in text
    assert calls == [[]]
    assert runner.current() is None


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
