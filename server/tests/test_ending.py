"""任务结束来源与运行记录落盘。"""

from __future__ import annotations

import json

import pytest

from app.core.state import TaskRun, TaskRunner, TaskState
from app.core.supervisor import PollResult, supervise


class _Job:
    def __init__(self, result: PollResult) -> None:
        self.result = result
        self.stopped = 0

    def poll(self) -> PollResult:
        return self.result

    def stop(self, reason: str = "") -> None:
        self.stopped += 1


def test_finish_records_source_in_dict(tmp_path):
    runner = TaskRunner(tmp_path)
    run = runner.try_start("starrail", "星铁·完整运行")
    runner.finish(run, TaskState.SUCCESS, source="engine", reason="任务完成")
    data = run.to_dict()
    assert data["end_source"] == "engine"
    assert data["end_reason"] == "任务完成"


def test_finish_infers_default_source(tmp_path):
    runner = TaskRunner(tmp_path)
    run = runner.try_start("genshin", "原神·一条龙")
    runner.finish(run, TaskState.STOPPED, error="用户停止")
    assert run.end_source == "user_stop"
    assert run.end_reason == "用户停止"


def test_run_record_persisted_and_reloaded(tmp_path):
    runner = TaskRunner(tmp_path)
    run = runner.try_start("genshin", "原神·一条龙")
    runner.finish(
        run, TaskState.FAILED, error="超过 10 分钟没有新的进展",
        source="stalled", reason="超过 10 分钟没有新的进展",
    )
    path = tmp_path / f"{run.run_id}.json"
    assert path.is_file()
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["end_source"] == "stalled"
    assert saved["state"] == "failed"

    again = TaskRunner(tmp_path)
    history = again.history(10)
    assert [r.run_id for r in history] == [run.run_id]
    assert history[0].end_source == "stalled"
    assert history[0].end_reason == "超过 10 分钟没有新的进展"


def test_corrupt_record_skipped(tmp_path):
    (tmp_path / "bad.json").write_text("{not json", encoding="utf-8")
    runner = TaskRunner(tmp_path)
    assert runner.history(10) == []


def test_supervisor_marks_stuck_and_success(tmp_path):
    runner = TaskRunner(tmp_path)
    run = runner.try_start("genshin", "原神·一条龙")
    job = _Job(PollResult(state="stuck", note="超过 10 分钟没有新的进展"))
    assert supervise(runner, run, job, tick=0) == TaskState.FAILED
    assert run.end_source == "stalled"
    assert job.stopped == 1

    run2 = runner.try_start("genshin", "原神·一条龙")
    supervise(runner, run2, _Job(PollResult(state="success")), tick=0)
    assert run2.end_source == "engine"


def test_stop_source_schedule_and_chain(tmp_path, monkeypatch):
    from app.core import tasks as core_tasks

    runner = TaskRunner(tmp_path)
    monkeypatch.setattr(core_tasks, "RUNNER", runner)
    monkeypatch.setattr(core_tasks, "detect_all", lambda: {})
    monkeypatch.setattr(core_tasks, "cleanup", lambda game, log=None: [])

    run = runner.try_start("starrail", "星铁·完整运行")
    core_tasks.stop_current(source="schedule_reset", reason="定时任务重置")
    assert run.end_source == "schedule_reset"
    assert run.end_reason == "定时任务重置"

    run2 = runner.try_start("starrail", "星铁·完整运行")
    core_tasks.stop_current(source="chain_stop", reason="任务链停止")
    assert run2.end_source == "chain_stop"

    run3 = runner.try_start("starrail", "星铁·完整运行")
    core_tasks.stop_current()
    assert run3.end_source == "user_stop"


def test_scheduler_reset_passes_reset_source(monkeypatch, tmp_path):
    from app.core import tasks as core_tasks
    from app.core import scheduler
    from app.engine import cleanup as cleanup_mod

    from app.core.state import RUNNER as runner

    monkeypatch.setattr(core_tasks, "RUNNER", runner)
    monkeypatch.setattr(core_tasks, "detect_all", lambda: {})
    monkeypatch.setattr(core_tasks, "cleanup", lambda game, log=None: [])
    monkeypatch.setattr(cleanup_mod, "cleanup_all", lambda: [])

    seen: list[str] = []
    real_stop = core_tasks.stop_current

    def spy(source="user_stop", reason="用户停止"):
        seen.append(source)
        return real_stop(source=source, reason=reason)

    monkeypatch.setattr(core_tasks, "stop_current", spy)
    runner.try_start("starrail", "星铁·完整运行")
    scheduler.reset_environment()
    assert seen == ["schedule_reset"]
