"""进展来源不可读 ≠ 没有进展。

三个会话在日志/运行记录读不到时都要标 progress_observable=False，
监督循环不按无进展判卡死；会话自己的卡死判定也要被跳过。
"""

from __future__ import annotations

import time
from pathlib import Path

from app.core.logstream import LogStream
from app.core.stall import StallWatch
from app.core.state import TaskRunner
from app.core.supervisor import PollResult, supervise
from app.engine.bgi import BgiSession
from app.engine.m7a_session import M7aSession
from app.engine.maa_session import MaaSession


class _FakeMaa:
    def __init__(self, online: bool = True) -> None:
        self._online = online

    def online(self) -> bool:
        return self._online

    def submit_heartbeat(self) -> str:
        return ""

    def take_result(self, task_id: str):
        return None

    def submit(self, task_type: str, run=None) -> str:
        return "hb"

    def current_task(self) -> str:
        return "running_task"


def test_m7a_unobservable_not_stuck(tmp_path: Path):
    exe = tmp_path / "m7a.exe"
    exe.write_bytes(b"")
    (tmp_path / "logs" / "runs").mkdir(parents=True)
    stall = StallWatch(started_at=time.monotonic() - 20 * 60)
    session = M7aSession(exe, "main", stall=stall)
    session.attach("20270101-000000-abcd")  # 但日志文件并不存在

    poll = session.poll()
    assert poll.progress_observable is False
    assert poll.state is None, "读不到来源时不能按无进展判卡死"


def test_m7a_unobservable_still_hard_cap(tmp_path: Path):
    exe = tmp_path / "m7a.exe"
    exe.write_bytes(b"")
    (tmp_path / "logs" / "runs").mkdir(parents=True)
    stall = StallWatch(started_at=time.monotonic() - 7 * 3600)
    session = M7aSession(exe, "main", stall=stall)
    session.attach("20270101-000000-abcd")

    poll = session.poll()
    assert poll.progress_observable is False
    assert poll.state == "stuck", "读不到来源时仍保留 6 小时绝对兜底"


def test_bgi_unobservable_not_stuck(tmp_path: Path):
    exe = tmp_path / "BetterGI.exe"
    exe.write_bytes(b"")
    session = BgiSession(exe)
    session._stream = LogStream(tmp_path / "log" / "missing.log")
    session._started = time.monotonic() - 20 * 60
    session._next_alive = time.monotonic() + 3600
    session._alive = True

    poll = session.poll()
    assert poll.progress_observable is False
    assert poll.state is None


def test_maa_downgraded_is_unobservable(tmp_path: Path):
    session = MaaSession(_FakeMaa(), "hb-1", asst_log=tmp_path / "no-asst.log")
    poll = session.poll()
    assert poll.progress_observable is False
    assert poll.state is None


class _SeqJob:
    def __init__(self, results: list[PollResult]) -> None:
        self._results = results
        self.stops = 0

    def poll(self) -> PollResult:
        return self._results.pop(0) if len(self._results) > 1 else self._results[0]

    def stop(self, reason: str = "") -> None:
        self.stops += 1


def test_supervisor_ignores_unobservable_stuck_and_logs(tmp_path: Path):
    runner = TaskRunner(tmp_path)
    run = runner.try_start("genshin", "原神·一条龙")
    job = _SeqJob(
        [
            PollResult(state="stuck", note="超过 10 分钟没有新的进展", progress_observable=False),
            PollResult(progress_observable=False),
            PollResult(state="success"),
        ]
    )
    state = supervise(runner, run, job, tick=0)
    assert state.value == "success"
    assert job.stops == 0
    assert any("降级" in line for line in run.log_tail)
    assert any("恢复可读" in line for line in run.log_tail)
