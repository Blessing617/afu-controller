"""MuMu 模拟器控制：启动、就绪判定、关闭。

为什么要单独一层
----------------
启动方舟时不能「等固定 20 秒就认为模拟器好了」——实测冷启动明显更久，
MAA 会在 adb 还没监听时被拉起，连不上模拟器。这里只管一件事：
用 MuMuManager 自己的输出判断「安卓系统到底起没起来」。

判定标准（两个都要满足）：
1. MuMuManager info -v all 里该实例 is_android_started 为真
2. 该实例的 adb 端口能连通（MAA 就是靠它连模拟器的）

只满足第一条时，adb 可能还在初始化，MAA 照样连不上。
"""

from __future__ import annotations

import json
import socket
import time
from pathlib import Path

from . import proc

# 默认 adb 端口（MuMu 12 的 index=0 实例）。真实值以 MAA 配置里的 Address 为准。
DEFAULT_ADB_PORT = 16384
DEFAULT_READY_TIMEOUT = 120.0
TICK_SECONDS = 1.0


def launch(manager: str, instance: int = 0, timeout: float = 30.0) -> tuple[bool, str]:
    """启动模拟器实例，返回 (是否成功, 失败说明)。

    命令自身秒回，不代表已经启动完成——这里只回答「启动请求有没有被接受」。
    失败时把 MuMuManager 的 errmsg 带出来：实测最常见的 -503
    「mainnx connect failed」意思是 MuMu 后台服务没起来，
    用户手动打开一次 MuMu 就好，比干等 120 秒超时有用得多。
    """
    if not manager:
        return False, "没有配置 MuMuManager 路径"
    try:
        out = proc.run(
            [manager, "control", "-v", str(instance), "launch"], timeout=timeout
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"启动模拟器命令失败：{exc}"

    text = (out.stdout or b"").decode("utf-8", errors="replace").strip()
    if (out.returncode or 0) == 0:
        return True, ""

    detail = text[:200]
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            detail = str(data.get("errmsg") or data.get("error") or "").strip()
            code = data.get("errcode")
            if code:
                detail += f"（errcode {code}）"
    except Exception:  # noqa: BLE001
        pass

    hint = ""
    if "mainnx" in detail.lower():
        hint = "；这是 MuMu 后台服务没起来，手动打开一次 MuMu 即可"
    return False, "启动模拟器失败：" + (detail or "未知原因") + hint


def instances(manager: str, timeout: float = 20.0) -> dict:
    """取所有实例的状态。取不到时返回空字典，不抛异常。"""
    if not manager:
        return {}
    try:
        out = proc.run([manager, "info", "-v", "all"], timeout=timeout)
        data = json.loads((out.stdout or b"").decode("utf-8", errors="replace"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _entry_of(data: dict, instance: int) -> dict:
    for value in data.values():
        if not isinstance(value, dict):
            continue
        index = value.get("index")
        if index is not None and str(index) != str(instance):
            continue
        return value
    return {}


def adb_open(port: int, host: str = "127.0.0.1", timeout: float = 0.5) -> bool:
    """adb 端口能不能连上。"""
    if not port:
        return True
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except Exception:  # noqa: BLE001
        return False


def instance_state(manager: str, instance: int = 0, adb_port: int = 0) -> str:
    """实例状态：ready / android_started / starting / stopped / unknown。"""
    data = instances(manager)
    if not data:
        return "unknown"
    entry = _entry_of(data, instance)
    if not entry:
        return "stopped"
    if not entry.get("is_android_started"):
        return "starting" if (entry.get("is_process_started") or entry.get("is_process_started")) else "stopped"
    if adb_port and not adb_open(adb_port):
        return "android_started"
    return "ready"


def wait_ready(
    manager: str,
    *,
    instance: int = 0,
    adb_port: int = 0,
    timeout: float = DEFAULT_READY_TIMEOUT,
    tick: float = TICK_SECONDS,
    should_stop=None,
    on_tick=None,
) -> tuple[bool, str]:
    """等到模拟器真正就绪。

    返回 (是否就绪, 原因)。超时时原因里写明卡在哪一步，任务日志直接可用。
    should_stop 返回 True 时提前结束（用户点了停止）。
    """
    deadline = time.monotonic() + max(1.0, timeout)
    last = ""
    while time.monotonic() < deadline:
        if should_stop is not None and should_stop():
            return False, "用户停止"
        state = instance_state(manager, instance, adb_port)
        if state == "ready":
            return True, ""
        if state != last:
            last = state
            if on_tick is not None:
                try:
                    on_tick(state)
                except Exception:  # noqa: BLE001
                    pass
        time.sleep(tick)
    detail = {
        "starting": "安卓系统还没启动完成",
        "android_started": f"安卓已启动但 adb 端口 {adb_port} 连不上",
        "stopped": "模拟器实例没有启动",
        "unknown": "读不到 MuMu 实例状态",
    }.get(last, "状态未知")
    return False, f"等待模拟器就绪超时（{int(timeout)} 秒）：{detail}"
