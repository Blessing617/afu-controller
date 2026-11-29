import pytest

from app.core.state import TaskRun, TaskRunner, TaskState
from app.engine import maa


def _run() -> tuple[TaskRunner, TaskRun]:
    runner = TaskRunner()
    run = runner.try_start("arknights", "明日方舟·一键长草")
    return runner, run


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    monkeypatch.setattr(maa, "_spawn", lambda *a, **k: True)
    monkeypatch.setattr(maa, "_kill_maa", lambda: True)
    monkeypatch.setattr(maa, "_wait", lambda *a, **k: False)
    monkeypatch.setattr(maa, "minimize", lambda *a, **k: False)
    monkeypatch.setattr(maa.MAA, "online", lambda: False)


def test_retry_succeeds_second_attempt(monkeypatch):
    calls = []

    def fake_once(*a, **k):
        calls.append(1)
        return (False, "MAA 启动后退出（未上线）") if len(calls) == 1 else (True, "")

    monkeypatch.setattr(maa, "_ensure_once", fake_once)
    runner, run = _run()
    assert maa.ensure_online({"maa": {"path": "C:/fake/MAA.exe"}}, runner, run) is True
    assert len(calls) == 2
    assert any("第 2 次尝试" in line for line in run.log_tail)
    assert any("自动重试成功" in line for line in run.log_tail)


def test_both_attempts_fail_records_reason(monkeypatch):
    monkeypatch.setattr(
        maa, "_ensure_once", lambda *a, **k: (False, "MAA 启动后退出（未上线）")
    )
    runner, run = _run()
    assert maa.ensure_online({"maa": {"path": "C:/fake/MAA.exe"}}, runner, run) is False
    assert run.error == "MAA 启动后退出（未上线）"


def test_stop_during_wait_aborts(monkeypatch):
    monkeypatch.setattr(maa, "_ensure_once", lambda *a, **k: (False, "用户停止"))
    runner, run = _run()
    run.ended_at = 1.0  # 模拟用户已停止
    assert maa.ensure_online({"maa": {"path": "C:/fake/MAA.exe"}}, runner, run) is False


def test_ensure_once_waits_for_emulator(monkeypatch):
    monkeypatch.setattr(maa.mumu, "instance_state", lambda *a, **k: "stopped")
    monkeypatch.setattr(maa.mumu, "launch", lambda *a, **k: (True, ""))
    monkeypatch.setattr(
        maa.mumu, "wait_ready", lambda *a, **k: (False, "等待模拟器就绪超时（120 秒）：模拟器实例没有启动")
    )
    spawned = []
    monkeypatch.setattr(maa, "_spawn", lambda *a, **k: spawned.append(1) or True)
    runner, run = _run()
    ok, why = maa._ensure_once(
        {"maa": {"path": "C:/fake/MAA.exe"}, "mumu": {"path": "C:/fake/MuMuManager.exe"}},
        runner, run, "C:/fake/MAA.exe", 120.0, 90.0,
    )
    assert ok is False and "等待模拟器就绪超时" in why
    assert spawned == []  # 没就绪就别启动 MAA


def test_launch_failure_fails_fast(monkeypatch):
    """MuMu 后台服务没起来时，应该立刻报原因，而不是干等 120 秒。"""
    monkeypatch.setattr(maa.mumu, "instance_state", lambda *a, **k: "stopped")
    monkeypatch.setattr(
        maa.mumu, "launch", lambda *a, **k: (False, "启动模拟器失败：mainnx connect failed（errcode -503）")
    )
    spawned = []
    monkeypatch.setattr(maa, "_spawn", lambda *a, **k: spawned.append(1) or True)
    runner, run = _run()
    ok, why = maa._ensure_once(
        {"maa": {"path": "C:/fake/MAA.exe"}, "mumu": {"path": "C:/fake/MuMuManager.exe"}},
        runner, run, "C:/fake/MAA.exe", 120.0, 90.0,
    )
    assert ok is False
    assert "mainnx" in why
    assert spawned == []


def test_ensure_once_detects_maa_exit_before_online(monkeypatch):
    monkeypatch.setattr(maa.mumu, "instance_state", lambda *a, **k: "ready")
    monkeypatch.setattr(maa, "ALIVE_CHECK_SECONDS", 0.0)
    alive_calls = {"n": 0}

    def fake_alive():
        alive_calls["n"] += 1
        return alive_calls["n"] == 1  # 启动前的残留检查有一次，之后进程已退出

    monkeypatch.setattr(maa, "_maa_alive", fake_alive)
    runner, run = _run()
    ok, why = maa._ensure_once(
        {"maa": {"path": "C:/fake/MAA.exe"}, "mumu": {"path": "C:/fake/MuMuManager.exe"}},
        runner, run, "C:/fake/MAA.exe", 120.0, 90.0,
    )
    assert ok is False
    assert why == "MAA 启动后退出（未上线）"


def test_ensure_once_success_when_online(monkeypatch):
    monkeypatch.setattr(maa.mumu, "instance_state", lambda *a, **k: "ready")
    monkeypatch.setattr(maa.MAA, "online", lambda: True)
    runner, run = _run()
    ok, why = maa._ensure_once(
        {"maa": {"path": "C:/fake/MAA.exe"}, "mumu": {"path": "C:/fake/MuMuManager.exe"}},
        runner, run, "C:/fake/MAA.exe", 120.0, 90.0,
    )
    assert ok is True and why == ""
