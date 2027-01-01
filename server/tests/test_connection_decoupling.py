"""任务与手机连接解耦：断连/重试不影响正在跑的任务。"""

from __future__ import annotations

import threading
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core import tasks as core_tasks
from app.core.state import RUNNER, TaskConflict, TaskRun, TaskState
from app.api import tasks as tasks_api


def _reset_runner() -> None:
    RUNNER._current = None
    RUNNER._history.clear()


def test_ws_disconnect_only_removes_push_client(monkeypatch):
    """WebSocket 断开只移除推送客户端，不碰任务。"""
    from app.api import ws as ws_mod

    hub = ws_mod.Hub()

    class FakeWs:
        def __init__(self) -> None:
            self.sent: list[str] = []

        async def accept(self) -> None:
            pass

        async def send_text(self, text: str) -> None:
            self.sent.append(text)

    import asyncio

    fake = FakeWs()
    asyncio.run(hub.connect(fake))
    _reset_runner()
    run = RUNNER.try_start("starrail", "星铁·完整运行")
    hub.broadcast({"type": "task", "event": "started", "task": run.to_dict()})
    hub.disconnect(fake)
    hub.broadcast({"type": "task", "event": "log", "task": run.to_dict()})
    assert RUNNER.current() is run
    assert run.state is TaskState.RUNNING
    assert run.ended_at is None
    _reset_runner()


def test_http_client_disconnect_does_not_stop_task(monkeypatch):
    """HTTP 客户端断开后，后台任务继续运行，进程不被清理。"""
    _reset_runner()
    started = threading.Event()
    release = threading.Event()
    cleaned: list[str] = []

    def fake_run_daily(runner, run, exe, tasks=None):
        started.set()
        release.wait(5)
        runner.finish(run, TaskState.SUCCESS, source="engine", reason="任务完成")
        return TaskState.SUCCESS

    monkeypatch.setattr(core_tasks, "precheck", lambda game: {"m7a": {"path": "x"}})
    monkeypatch.setattr("app.engine.m7a.run_daily", fake_run_daily)
    monkeypatch.setattr(
        core_tasks, "maybe_auto_cleanup", lambda game, state, log=None: cleaned.append(state) or []
    )
    monkeypatch.setattr(core_tasks, "_quiet_other_tools", lambda game: None)
    from app.engine import m7a_config

    monkeypatch.setattr(m7a_config, "apply_switches", lambda path, ids: "已写回")
    monkeypatch.setattr(m7a_config, "config_path", lambda exe: Path("config.yaml"))

    app = FastAPI()
    app.include_router(tasks_api.router)
    with TestClient(app) as client:
        resp = client.post("/api/tasks/starrail/run", json={"tasks": ["daily_enable"]})
        assert resp.status_code == 200
        run_id = resp.json()["run_id"]
        assert started.wait(3)
        assert RUNNER.current() is not None
        # 退出 with：TestClient / 连接关闭
    time.sleep(0.2)
    assert RUNNER.current() is not None
    assert RUNNER.current().run_id == run_id
    assert RUNNER.current().state is TaskState.RUNNING
    assert cleaned == []
    release.set()
    for _ in range(100):
        if RUNNER.current() is None:
            break
        time.sleep(0.05)
    assert cleaned == ["success"]
    _reset_runner()


def test_same_game_retry_returns_running_task(monkeypatch):
    _reset_runner()
    current = TaskRun(
        run_id="same-game",
        game="starrail",
        title="星铁·完整运行",
        state=TaskState.RUNNING,
        started_at=time.time(),
    )

    def fake_start_single(game, *, chain_id="", tasks=None):
        raise TaskConflict(current)

    monkeypatch.setattr(core_tasks, "start_single", fake_start_single)
    app = FastAPI()
    app.include_router(tasks_api.router)
    client = TestClient(app)
    resp = client.post("/api/tasks/starrail/run", json={"tasks": ["daily_enable"]})
    assert resp.status_code == 200
    assert resp.json()["run_id"] == "same-game"
    assert resp.json()["state"] == "running"

    resp2 = client.post("/api/tasks/genshin/run", json={})
    assert resp2.status_code == 409
    assert resp2.json()["detail"]["error"] == "busy"


def test_chain_running_still_blocks_single_start(monkeypatch):
    from app.core.orchestrator import ORCH

    monkeypatch.setattr(ORCH, "is_running", lambda: True)
    app = FastAPI()
    app.include_router(tasks_api.router)
    resp = TestClient(app).post("/api/tasks/starrail/run", json={})
    assert resp.status_code == 409
