"""MAA（明日方舟）适配器 —— 基于官方「远程控制协议」。

MAA 主动轮询我们的端点取任务、执行完再回报结果。所以这一侧不需要启动任何进程。

协议要点（实测 + 源码 `src/MaaWpfGui/Services/RemoteControl/RemoteControlService.cs`）：
- `getTask` 的 POST 可能没有 body；不能用缺字段来拒绝
- `device` 可能是空字符串，不能当唯一键
- 同一 task id 不会重复执行，用完即弃（所以每次心跳都要新 id）
- **`HeartBeat`** 任务走“立即执行”队列，回报的 `payload` 是 MAA 当前正在执行的
  顺序任务 id，空闲时为空字符串 —— 这是官方给的状态查询
- 一次 `LinkStart` 从头到尾都是**同一个** `_currentSequentialTaskId`，
  所以心跳只能回答「在不在跑」，**不能当进展用**

判定分工：
- 判活 / 离线：心跳 + `getTask` 轮询
- 终态：`reportStatus` 的 SUCCESS / FAILED
- 进展：MAA 自己的 `debug/asst.log` 字节增长（远程控制协议没有中间进度）

启动链路（2026-11-29 重写）
--------------------------
早先用「固定 20 秒等模拟器、4 秒等窗口」的拍脑袋时序，结果 MuMu 冷启动没完成，
MAA 就连不上模拟器；失败后自动清理又把 MAA 与模拟器一起关掉，用户只能手动点第二次。

现在：
1. 先用 MuMuManager 自己的状态等**模拟器真正就绪**（安卓已启动 + adb 端口可连）；
2. 就绪后才启动 MAA，并盯着进程存活：没上线就退出 = 本次尝试失败；
3. 整个序列最多尝试两次。第一次失败只清 MAA 残留、保留已就绪的模拟器；
4. 两次都失败才把原因交给上层进入终态（那时才轮到自动清理）。
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path

from ..platform import mumu, proc
from ..core.state import TaskRunner, TaskRun, TaskState
from ..platform.window import minimize
from . import compat, version

TASK_TITLE = "明日方舟·一键长草"
ONLINE_WINDOW_SECONDS = 15   # 15 秒内来轮询过就算在线
HEARTBEAT_SECONDS = 15       # 心跳间隔
WATCH_TICK = 2               # 会话检查间隔
HARD_CAP_SECONDS = 6 * 3600

# 启动参数（可用配置覆盖，主要是给排查留口子）
MAX_ATTEMPTS = 2
READY_TIMEOUT_SECONDS = 120.0
ONLINE_TIMEOUT_SECONDS = 90.0
ALIVE_CHECK_SECONDS = 2.0
DEFAULT_ADB_PORT = mumu.DEFAULT_ADB_PORT


class MaaAdapter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._queue: list[dict] = []
        self._pending: dict[str, TaskRun] = {}
        self._results: dict[str, dict] = {}
        self._heartbeats: dict[str, float] = {}
        self._maa_task = ""
        self._last_poll = 0.0
        self._polls = 0

    # ---- 状态 ----
    def online(self) -> bool:
        with self._lock:
            return (time.monotonic() - self._last_poll) < ONLINE_WINDOW_SECONDS

    def stats(self) -> dict:
        with self._lock:
            return {
                "online": (time.monotonic() - self._last_poll) < ONLINE_WINDOW_SECONDS,
                "polls": self._polls,
                "queued": len(self._queue),
                "pending": len(self._pending),
                "current_task": self._maa_task,
                "last_poll_seconds_ago": (
                    round(time.monotonic() - self._last_poll, 1) if self._polls else None
                ),
            }

    # ---- MAA 侧调用 ----
    def take_tasks(self) -> list[dict]:
        with self._lock:
            self._last_poll = time.monotonic()
            self._polls += 1
            items = self._queue
            self._queue = []
            return items

    def on_report(self, task_id: str, status: str, payload: str) -> dict:
        with self._lock:
            # 心跳回报：只更新「当前在跑哪个任务」，不改变任务状态
            if task_id in self._heartbeats:
                self._heartbeats.pop(task_id, None)
                self._maa_task = str(payload or "")
                return {"matched": False, "kind": "heartbeat", "current": self._maa_task}

            run = self._pending.pop(task_id, None)
            self._results[task_id] = {
                "status": status.upper(),
                "payload": payload,
                "at": time.monotonic(),
            }
        # 终态不在这里写，由会话层统一收敛（适配器不许直接改任务状态）
        return {"matched": run is not None, "kind": "task"}

    # ---- 编排侧调用 ----
    def submit(self, task_type: str, run: TaskRun | None = None) -> str:
        task_id = uuid.uuid4().hex
        with self._lock:
            self._queue.append({"id": task_id, "type": task_type})
            if run is not None:
                self._pending[task_id] = run
        return task_id

    def submit_heartbeat(self) -> str:
        beat_id = uuid.uuid4().hex
        with self._lock:
            self._queue.append({"id": beat_id, "type": "HeartBeat"})
            self._heartbeats[beat_id] = time.monotonic()
            # 只保留最近 20 个未回报的心跳，避免 MAA 不回时无限堆积
            if len(self._heartbeats) > 20:
                for old in sorted(self._heartbeats, key=self._heartbeats.get)[:10]:
                    self._heartbeats.pop(old, None)
        return beat_id

    def take_result(self, task_id: str) -> dict | None:
        with self._lock:
            return self._results.pop(task_id, None)

    def current_task(self) -> str:
        with self._lock:
            return self._maa_task

    # ---- 会话 ----
    def watch(
        self,
        runner: TaskRunner,
        run: TaskRun,
        task_id: str,
        *,
        asst_log: Path | None = None,
    ) -> TaskState:
        """等待任务结束（兼容入口）。判定逻辑在 `maa_session.MaaSession`。"""
        from ..core.supervisor import supervise
        from .maa_session import MaaSession

        session = MaaSession(self, task_id, asst_log=asst_log)
        if session.downgraded:
            runner.append_log(run, "⚠ 读不到 MAA 日志，进展判定降级为心跳 + 兜底上限")
        return supervise(runner, run, session)


MAA = MaaAdapter()

# 兼容旧导入路径
from .maa_session import asst_log_path  # noqa: E402,F401


# ---------- 自动启动（免去手动开 MAA / MuMu）----------
def _spawn(path: str, args: list[str] | None = None) -> bool:
    """后台启动一个程序，父进程退出也不影响它。"""
    exe = Path(path)
    if not exe.is_file():
        return False
    try:
        proc.spawn([str(exe)] + (args or []), cwd=str(exe.parent))
        return True
    except Exception:
        return False


def _maa_alive() -> bool:
    return proc.alive("MAA.exe")


def _kill_maa() -> bool:
    try:
        out = proc.run(["taskkill", "/F", "/IM", "MAA.exe"], timeout=20)
        return (out.returncode or 0) == 0
    except Exception:  # noqa: BLE001
        return False


def adb_port_of(maa_exe: str) -> int:
    """从 MAA 配置里读它连的 adb 端口；读不到用默认 16384。

    路径：config/gui.new.json → Configurations.<Current>.Gui.ConnectSettings.Address
    """
    try:
        path = Path(maa_exe).parent / "config" / "gui.new.json"
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
        confs = cfg.get("Configurations") or {}
        current = cfg.get("Current") or ""
        conf = confs.get(current) or (next(iter(confs.values())) if confs else {})
        address = str(((conf.get("Gui") or {}).get("ConnectSettings") or {}).get("Address") or "")
        if ":" in address:
            return int(address.rsplit(":", 1)[1])
    except Exception:  # noqa: BLE001
        pass
    return DEFAULT_ADB_PORT


def _log_version(paths: dict, runner: TaskRunner, run: TaskRun) -> bool:
    """把版本与兼容结论写进日志；版本过旧时返回 False（拒绝启动）。"""
    maa_exe = (paths.get("maa") or {}).get("path", "")
    text = version.describe("maa", maa_exe)
    info = compat.resolve("maa", version.tool_version("maa", maa_exe))
    if info["label"]:
        text += f"（{info['label']}）"
    runner.append_log(run, text)
    if info["status"] == "too_old":
        runner.append_log(run, info["message"])
        run.error = info["message"]
        return False
    if info["status"] == "untested":
        runner.append_log(run, "⚠ " + info["message"])
    return True


def ensure_online(
    paths: dict,
    runner: TaskRunner,
    run: TaskRun,
    *,
    attempts: int = MAX_ATTEMPTS,
    ready_timeout: float = READY_TIMEOUT_SECONDS,
    online_timeout: float = ONLINE_TIMEOUT_SECONDS,
) -> bool:
    """确保 MAA 在线：不在线就拉起模拟器与 MAA，失败会自动重试。

    成功返回 True；失败返回 False 并把原因写进 run.error。
    重试过程中**不**关模拟器、也**不**触发上层自动清理（清理只在最终终态）。
    """
    if MAA.online():
        runner.append_log(run, "MAA 已在线")
        return True

    maa_exe = (paths.get("maa") or {}).get("path", "")
    if not maa_exe:
        runner.append_log(run, "未找到 MAA 路径")
        run.error = "未找到 MAA，请先在设置中指定路径"
        return False

    if not _log_version(paths, runner, run):
        return False

    last_reason = ""
    for attempt in range(1, max(1, attempts) + 1):
        if attempt > 1:
            runner.append_log(run, f"第 {attempt} 次尝试启动方舟环境…")
        ok, reason = _ensure_once(
            paths, runner, run, maa_exe, ready_timeout, online_timeout
        )
        if ok:
            if attempt > 1:
                runner.append_log(run, f"自动重试成功（第 {attempt} 次尝试）")
            return True
        last_reason = reason
        if run.ended_at is not None:
            return False
        if attempt < attempts:
            runner.append_log(
                run, f"第 {attempt} 次尝试失败：{reason}；清理 MAA 残留后重试（模拟器保留）"
            )
            _kill_maa()
            if _wait(runner, run, 3, ""):
                return False

    run.error = last_reason or "MAA 未能上线"
    runner.append_log(run, f"启动失败：{run.error}")
    return False


def _ensure_once(
    paths: dict,
    runner: TaskRunner,
    run: TaskRun,
    maa_exe: str,
    ready_timeout: float,
    online_timeout: float,
) -> tuple[bool, str]:
    """一次完整的启动尝试：模拟器就绪 → 起 MAA → 等上线。"""
    manager = (paths.get("mumu") or {}).get("path", "")
    port = adb_port_of(maa_exe)

    if manager:
        state = mumu.instance_state(manager, 0, port)
        if state != "ready":
            if state in ("stopped", "unknown"):
                runner.append_log(run, "启动 MuMu 模拟器…")
                ok_launch, launch_detail = mumu.launch(manager)
                if not ok_launch:
                    runner.append_log(run, launch_detail)
                    # 命令明确失败且实例确实没在启动：不用干等 120 秒，
                    # 直接把原因交给上层（重试一次也一样快）
                    if mumu.instance_state(manager, 0, port) == "stopped":
                        return False, launch_detail
            runner.append_log(
                run,
                f"等待模拟器就绪（最多 {int(ready_timeout)} 秒，adb 端口 {port}）…",
            )

            def tick(state_text: str) -> None:
                note = {
                    "starting": "模拟器启动中…",
                    "android_started": "安卓系统已启动，正在等 adb 端口…",
                }.get(state_text, "")
                if note:
                    runner.append_log(run, note)

            ok, why = mumu.wait_ready(
                manager,
                adb_port=port,
                timeout=ready_timeout,
                should_stop=lambda: run.ended_at is not None,
                on_tick=tick,
            )
            if not ok:
                return False, why
        runner.append_log(run, "模拟器已就绪")

    if _maa_alive():
        runner.append_log(run, "检测到残留的 MAA 进程，先结束它")
        _kill_maa()
        _wait(runner, run, 2, "")

    runner.append_log(run, f"启动 MAA：{maa_exe}")
    if not _spawn(maa_exe):
        return False, "MAA 启动命令失败（路径不可执行）"

    # MAA 启动后会自动读取远程控制端点并轮询；把窗口收起来，免得抢游戏焦点
    _wait(runner, run, 4, "等待 MAA 窗口出现")
    if minimize("MAA.exe"):
        runner.append_log(run, "已最小化 MAA 窗口")
    if minimize("MuMuNxMain.exe"):
        runner.append_log(run, "已最小化 MuMu 窗口")

    started = time.monotonic()
    next_alive = started + ALIVE_CHECK_SECONDS
    while True:
        if run.ended_at is not None:
            return False, "用户停止"
        if MAA.online():
            runner.append_log(run, "MAA 已上线")
            return True, ""
        now = time.monotonic()
        if now >= next_alive:
            if not _maa_alive():
                return False, "MAA 启动后退出（未上线）"
            next_alive = now + ALIVE_CHECK_SECONDS
        if now - started >= online_timeout:
            return False, f"等待 MAA 上线超时（{int(online_timeout)} 秒）"
        time.sleep(0.5)


def _wait(runner: TaskRunner, run: TaskRun, seconds: float, note: str) -> bool:
    """可被打断的等待。返回 True 表示等待期间任务已被停止。"""
    if note:
        runner.append_log(run, note)
    deadline = time.monotonic() + seconds
    while True:
        if run.ended_at is not None:
            return True
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        time.sleep(min(0.2, remaining))


def RUNNER_FINISH(run: TaskRun, state: TaskState, *, error: str = "") -> None:
    """延迟导入 RUNNER，避免循环依赖。"""
    from ..core.state import RUNNER

    RUNNER.finish(run, state, error=error)
