"""识别三个自动化工具**实际运行**的版本。

为什么不能信目录名
------------------
MAA 的安装目录名可能是「MAA-v5.17.2-win-x64」，而程序早已自我更新到 6.x。
用目录名当版本，会在升级后误判成旧版。

来源优先级
----------
1. 可执行文件的版本资源（Windows VS_FIXEDFILEINFO）——MAA / BetterGI 都有
2. 工具自己的查询命令——三月七的 m7a.exe 没有版本资源，但 --status --json 给 version
3. 读不到就是「未知版本」，不阻塞启动

结果缓存 10 分钟：这三个版本在一次会话里不会变，但每次任务都读一遍文件没必要。
"""

from __future__ import annotations

import ctypes
import json
import struct
import sys
import time
from ctypes import wintypes
from pathlib import Path

from ..platform import proc

CACHE_SECONDS = 600
_STATUS_TIMEOUT = 25

_cache: dict[str, tuple[float, object]] = {}


def _cached(key: str):
    item = _cache.get(key)
    if item is None:
        return None
    at, value = item
    if time.monotonic() - at > CACHE_SECONDS:
        return None
    return value


def _store(key: str, value) -> None:
    _cache[key] = (time.monotonic(), value)


def _normalize(raw: str) -> str:
    """6.23.2.0 → 6.23.2；v2026.11.30 保留原样（去掉前导 v 由调用方决定）。"""
    text = (raw or "").strip()
    if not text:
        return ""
    if text.startswith(("v", "V")):
        return text
    parts = text.split(".")
    while len(parts) > 3 and parts[-1] in ("0", ""):
        parts.pop()
    return ".".join(parts)


def file_version(path: str | Path) -> str:
    """读 Windows 可执行文件的版本号；读不到返回空串。"""
    if sys.platform != "win32":
        return ""
    p = str(path)
    try:
        ver = ctypes.WinDLL("version", use_last_error=True)
        size = ver.GetFileVersionInfoSizeW(p, None)
        if not size:
            return ""
        buf = ctypes.create_string_buffer(size)
        if not ver.GetFileVersionInfoW(p, 0, size, buf):
            return ""
        ptr = ctypes.c_void_p()
        length = wintypes.UINT()
        # 查询根节点拿 VS_FIXEDFILEINFO
        if not ver.VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(length)):
            return ""
        if not ptr.value or length.value < 16:
            return ""
        data = ctypes.string_at(ptr, length.value)
        signature, _struc, ms, ls = struct.unpack_from("<IIII", data, 0)
        if signature != 0xFEEF04BD:
            return ""
        major, minor = ms >> 16, ms & 0xFFFF
        build, revision = ls >> 16, ls & 0xFFFF
        return _normalize(f"{major}.{minor}.{build}.{revision}")
    except Exception:  # noqa: BLE001
        return ""


def m7a_status(exe: str | Path) -> dict:
    """跑 m7a.exe --status --json，返回解析后的字典（失败返回空字典）。"""
    key = f"m7a-status:{exe}"
    cached = _cached(key)
    if cached is not None:
        return cached  # type: ignore[return-value]

    exe_path = Path(exe)
    result: dict = {}
    if exe_path.is_file():
        try:
            out = proc.run(
                [str(exe_path), "--status", "--json"],
                timeout=_STATUS_TIMEOUT,
                cwd=str(exe_path.parent),
            )
            text = (out.stdout or b"").decode("utf-8", errors="replace").strip()
            start = text.find("{")
            end = text.rfind("}")
            if 0 <= start < end:
                data = json.loads(text[start : end + 1])
                if isinstance(data, dict):
                    result = data
        except Exception:  # noqa: BLE001
            result = {}
    _store(key, result)
    return result


def m7a_data_dir(exe: str | Path) -> Path | None:
    """三月七的数据目录（v2026.11 起记录在 userdata 下）。"""
    status = m7a_status(exe)
    value = str(status.get("data_dir") or "").strip()
    return Path(value) if value else None


def tool_version(tool: str, exe: str | Path | None) -> str:
    """取某个工具的实际版本。tool: maa / bettergi / m7a。"""
    if not exe:
        return ""
    key = f"{tool}:{exe}"
    cached = _cached(key)
    if cached is not None:
        return str(cached)

    text = file_version(exe)
    if not text and tool == "m7a":
        text = str(m7a_status(exe).get("version") or "")

    _store(key, text)
    return text


def describe(tool: str, exe: str | Path | None) -> str:
    """给日志用的一句话。"""
    text = tool_version(tool, exe)
    name = {"maa": "MAA", "bettergi": "BetterGI", "m7a": "三月七"}.get(tool, tool)
    return f"{name} 版本 {text}" if text else f"{name} 版本未知（读不到版本信息）"
