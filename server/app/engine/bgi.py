"""BetterGI（原神）适配器。

已验证的要点：
- 必须管理员权限（游戏以管理员启动，否则无法模拟点击）
- 重跑前必须结束残留的 BetterGI 进程：已在运行的实例不会因为再次
  `--startOneDragon` 而重跑一条龙（新进程只把命令转给旧实例）
- 窗口必须在前台，否则 BGI 一直判定「不在游戏主界面」
- 没有退出码语义，完成判定靠日志

完成标志（实测，2026-11-06 / 11-08）
------------------------------------
BetterGI 一条龙跑完打印的是 **「一条龙和配置组任务结束」**
（`OneDragonFlowViewModel`）。早先代码等的是 `一条龙.*完成` 与
`正在关闭游戏和软件`，两个都匹配不上——结果是每次跑完都被判成
「退出但未检测到完成标志」。这里保留后者作为兼容，主力判据换成前者。

判定只看**本次运行**读到的日志（`LogStream` 从启动时的字节偏移开始），
绝不用「最近 N 行」那种会跨运行取到上一次内容的窗口。
"""

from __future__ import annotations

import subprocess
import time
from datetime import date
from pathlib import Path

from ..core.logstream import LogStream
from ..core.progress import bettergi_progress
from ..core.stall import OK, TOO_LONG, StallWatch
from ..core.state import TaskRun, TaskRunner, TaskState
from ..core.supervisor import PollResult, supervise
from ..platform import proc
from ..platform.window import activate
from .bgi_probe import describe as describe_probe
from . import compat, version

TASK_TITLE = "原神·一条龙"
# 进程存活检测：每次都要起一个 tasklist 子进程，没必要太频繁
ALIVE_CHECK_SECONDS = 15
# 兜底上限（真正的判据是进展，这个只防「一直有日志却永不结束」）
HARD_CAP_SECONDS = 6 * 3600
# 刚启动时日志文件还没创建是正常的，这个宽限期内不判「读不到来源」
LOG_GRACE_SECONDS = 120


def _log_candidates(exe: Path) -> list[Path]:
    """当天日志的候选路径。

    两种命名都见过：
    - 0.67.0 及更早：log/better-genshin-impactYYYYMMDD.log（按天一个新文件）
    - 新版改走 Serilog 滚动：当天写 log/better-genshin-impact.log，归档才带日期

    所以两个都试，有哪个用哪个，避免「升级后永远读不到当天日志」。
    """
    base = exe.parent / "log"
    return [
        base / f"better-genshin-impact{date.today():%Y%m%d}.log",
        base / "better-genshin-impact.log",
    ]


def _active_log(exe: Path) -> Path:
    """当前正在写的日志文件：优先今天带日期的，其次无日期的滚动文件。"""
    for path in _log_candidates(exe):
        if path.is_file():
            return path
    return _log_candidates(exe)[0]


def _dated(path: Path) -> str:
    """文件名里的日期段（YYYYMMDD）；无日期的滚动文件返回空串。"""
    import re

    m = re.search(r"(\d{8})\.log$", path.name)
    return m.group(1) if m else ""


def _today_log(exe: Path) -> Path:
    return _active_log(exe)


def _kill_bgi() -> bool:
    try:
        out = proc.run(
            ["taskkill", "/F", "/IM", "BetterGI.exe"],
            capture_output=True,
            timeout=20,
            stdin=subprocess.DEVNULL,
        )
        return out.returncode == 0
    except Exception:
        return False


def _bgi_alive() -> bool:
    try:
        out = proc.run(
            ["tasklist", "/FI", "IMAGENAME eq BetterGI.exe"],
            capture_output=True,
            timeout=8,
            stdin=subprocess.DEVNULL,
        )
        return b"BetterGI.exe" in out.stdout
    except Exception:
        return False


class BgiSession:
    """一次「一条龙」的会话。"""

    def __init__(self, exe: Path) -> None:
        self.exe = Path(exe)
        self._stream: LogStream | None = None
        self._stall = StallWatch()
        self._started = 0.0
        self._next_alive = 0.0
        self._alive = True
        self._start_notes: list[str] = []

    def start(self) -> None:
        if not self.exe.is_file():
            raise RuntimeError(f"未找到 BetterGI.exe：{self.exe}")

        # 结束残留实例（否则新实例只会转发命令、不重跑）
        if _bgi_alive():
            _kill_bgi()
            time.sleep(2)

        moved = activate("YuanShen.exe")
        self._note("原神窗口已前置" if moved else "原神当前未运行，将由 BetterGI 自行启动")

        # 新版 BetterGI 有对外健康接口；没有就说明按日志判断（这句话对排查很重要）
        self._note(describe_probe(self.exe))
        info = compat.resolve("bettergi", version.tool_version("bettergi", self.exe))
        line = version.describe("bettergi", self.exe)
        if info["label"]:
            line += f"（{info['label']}）"
        if info["status"] == "too_old":
            raise RuntimeError(line + "：" + info["message"])
        if info["status"] == "untested":
            self._note("⚠ " + info["message"])
        self._note(line)

        self._stream = LogStream(_today_log(self.exe))
        proc.spawn([str(self.exe), "--startOneDragon"], cwd=str(self.exe.parent))
        self._stall.progress()
        self._started = time.monotonic()
        self._next_alive = self._started + ALIVE_CHECK_SECONDS
        self._alive = True

    def _note(self, line: str) -> None:
        """启动阶段的说明：可能不止一条，攒起来一次性交给任务日志。"""
        self._start_notes.append(line)

    def poll(self) -> PollResult:
        if self._stream is None:
            return PollResult("failed", note="会话未启动")

        result = PollResult()
        # 跨零点 / 换命名规则时日志会换文件，换一条流继续读。
        # 只在「旧文件没了」或「旧文件是昨天的」时切换，避免在两份日志之间来回跳。
        current = _active_log(self.exe)
        if current != self._stream.path and current.is_file():
            old = self._stream.path
            stale = (not old.is_file()) or (
                _dated(old) != "" and _dated(old) != f"{date.today():%Y%m%d}"
            )
            if stale:
                self._stream = LogStream(current, from_start=True)

        lines = self._stream.read_new()
        result.lines = lines
        if lines:
            self._stall.progress()

        progress = bettergi_progress(self._stream.tail)
        result.markers = dict(progress.markers)

        if progress.terminal == "success":
            result.state = "success"
            result.note = progress.note
            return result
        if progress.terminal == "failed":
            result.state = "failed"
            result.note = progress.note or "BetterGI 进程级崩溃"
            return result

        now = time.monotonic()
        # 可观测 = 日志文件存在，或还在启动宽限期内（引擎还没来得及创建日志）
        observable = self._stream.path.is_file() or (now - self._started) < LOG_GRACE_SECONDS
        result.progress_observable = observable
        if now >= self._next_alive:
            self._alive = _bgi_alive()
            self._next_alive = now + ALIVE_CHECK_SECONDS

        if not self._alive:
            # 进程退出：只认本次运行读到的日志
            if progress.terminal == "success":
                result.state = "success"
                result.note = "BetterGI 已退出，本次日志里有完成标志"
            else:
                result.state = "failed"
                result.note = "BetterGI 退出但本次运行没有完成标志（可能中途失败，详见日志）"
            return result

        if now - self._started >= HARD_CAP_SECONDS:
            result.state = "timeout"
            result.note = f"运行超过 {HARD_CAP_SECONDS // 3600} 小时仍未结束"
            return result

        verdict = self._stall.verdict()
        if observable:
            if verdict != OK:
                result.state = "stuck"
                result.note = self._stall.reason()
                return result
        elif verdict == TOO_LONG:
            # 读不到日志时只保留绝对兜底
            result.state = "timeout"
            result.note = self._stall.reason()
            return result

        return result

    def stop(self, reason: str = "") -> None:
        # BetterGI 没有停止命令，只能结束进程
        _kill_bgi()

    @property
    def start_notes(self) -> list[str]:
        return list(getattr(self, "_start_notes", []))


def run_onedragon(runner: TaskRunner, run: TaskRun, exe: Path) -> TaskState:
    session = BgiSession(exe)
    try:
        session.start()
    except Exception as exc:  # noqa: BLE001
        runner.finish(
            run,
            TaskState.FAILED,
            error=f"启动失败：{exc}",
            source="exception",
            reason=f"启动失败：{exc}",
        )
        return TaskState.FAILED

    for note in session.start_notes:
        runner.append_log(run, note)
    runner.append_log(run, f"$ BetterGI.exe --startOneDragon")

    return supervise(runner, run, session)
