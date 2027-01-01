"""三月七小助手（M7A）适配器入口。

真正的会话逻辑在 `m7a_session.py`：启动/轮询/停止。
这里只保留「启动一次完整运行」这一层，以及一个读最近运行记录的兼容函数。
用户勾选的任务开关由 `m7a_config.py` 在启动前写回三月七的配置。
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.supervisor import supervise
from ..core.state import TaskRun, TaskRunner, TaskState
from .m7a_session import M7aSession, _decode  # noqa: F401 — _decode 供测试/排查复用
from ..platform.window import activate

TASK_ID = "main"
TASK_TITLE = "星铁·完整运行"


def _runs_dir(exe: Path) -> Path:
    from .m7a_session import resolve_runs_dir

    return resolve_runs_dir(exe)


def latest_run_record(exe: Path) -> dict:
    """读最近一次运行记录（兼容旧调用；新流程用 `M7aSession.read_record`）。"""
    runs = _runs_dir(exe)
    if not runs.is_dir():
        return {}
    files = sorted(runs.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        return {}
    try:
        return json.loads(files[0].read_text(encoding="utf-8"))
    except Exception:
        return {}


def run_daily(
    runner: TaskRunner,
    run: TaskRun,
    exe: Path,
    tasks: list[str] | None = None,
) -> TaskState:
    """执行一次三月七「完整运行」（`m7a.exe main`），阻塞直到结束。

    用户在阿福里勾选的任务开关已经在启动前写回三月七的 config.yaml，
    这里不再传 CLI 子任务 id——完整运行由三月七按它自己的开关与刷新状态执行。
    `tasks` 参数保留只为兼容旧调用签名，不再影响启动参数。
    """
    if not exe.is_file():
        runner.finish(
            run,
            TaskState.FAILED,
            error=f"未找到 m7a.exe：{exe}",
            source="exception",
            reason=f"未找到 m7a.exe：{exe}",
        )
        return TaskState.FAILED

    # 前置：把游戏窗口切到前台。窗口在后台时 M7A 能截图但点击无效，
    # 表现为日志里反复「切换至 手机菜单 时基准图像错误」。
    moved = activate("StarRail.exe")
    runner.append_log(
        run,
        "游戏窗口已前置" if moved else "游戏当前未运行，将由 M7A 自行启动（正常流程）",
    )

    session = M7aSession(exe, TASK_ID)
    try:
        run_id = session.start()
    except RuntimeError as exc:
        runner.finish(
            run, TaskState.FAILED, error=str(exc), source="exception", reason=str(exc)
        )
        return TaskState.FAILED

    run.engine_run_id = run_id
    runner.append_log(
        run,
        f"$ m7a.exe {TASK_ID} --after-finish None --detach --json"
        + (f"  → 运行编号 {run_id}" if run_id else "  → 未取到运行编号（按日志判定）"),
    )
    return supervise(runner, run, session)
