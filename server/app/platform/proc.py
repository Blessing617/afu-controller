"""子进程执行工具：抑制控制台窗口闪现。

背景（实测）：
服务用 PyInstaller `--windowed` 打包，进程本身没有控制台。
此时 `subprocess` 启动任意子进程（tasklist / taskkill / MuMuManager…）
都会为新进程创建一个控制台窗口——表现为屏幕上每 5 秒闪一下黑框。

统一通过 `CREATE_NO_WINDOW` 抑制。
"""

from __future__ import annotations

import subprocess

CREATE_NO_WINDOW = 0x08000000


def run(cmd: list[str], timeout: float = 15, cwd: str | None = None, **kwargs) -> subprocess.CompletedProcess:
    """执行命令并捕获输出，不弹窗口。

    多余的关键字（capture_output / stdin / creationflags …）会被忽略，
    统一由这里设置，避免调用点各写一套。
    """
    kwargs.pop("capture_output", None)
    kwargs.pop("stdin", None)
    kwargs.pop("creationflags", None)
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        timeout=timeout,
        stdin=subprocess.DEVNULL,
        creationflags=CREATE_NO_WINDOW,
    )


def spawn(cmd: list[str], cwd: str | None = None, **kwargs) -> subprocess.Popen:
    """后台启动一个进程，不弹窗口、不占用标准流。"""
    for k in ("stdin", "stdout", "stderr", "creationflags"):
        kwargs.pop(k, None)
    return subprocess.Popen(
        cmd,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
    )

# ---------------- 进程存活 ----------------
def process_names() -> set[str]:
    """枚举系统里正在运行的进程名（小写，含 .exe）。

    普通权限下 EnumProcesses 可能只枚举到很少的进程（实测 4 个），
    这时用 PowerShell 再取一次。两条路都失败时返回空集合，不抛异常。
    """
    names = _names_via_api()
    if len(names) < 20:
        names |= _names_via_powershell()
    return names


def alive(image: str) -> bool:
    """某个进程是否在跑（按镜像名，不区分大小写）。"""
    return image.lower() in process_names()


def _names_via_api() -> set[str]:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    names: set[str] = set()

    arr = (wintypes.DWORD * 4096)()
    needed = wintypes.DWORD()
    if not psapi.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(needed)):
        return names

    count = needed.value // ctypes.sizeof(wintypes.DWORD)
    buf = ctypes.create_unicode_buffer(1024)
    size = wintypes.DWORD(1024)
    for i in range(count):
        pid = arr[i]
        if pid == 0:
            continue
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            continue
        try:
            size.value = 1024
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                names.add(buf.value.rsplit("\\", 1)[-1].lower())
        finally:
            kernel32.CloseHandle(handle)
    return names


def _names_via_powershell() -> set[str]:
    try:
        out = run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "Get-Process | Select-Object -ExpandProperty Name"],
            timeout=15,
        )
    except Exception:
        return set()
    raw = out.stdout or b""
    text = ""
    for enc in ("utf-8", "gbk"):
        try:
            text = raw.decode(enc)
            break
        except Exception:
            continue
    if not text:
        text = raw.decode("utf-8", errors="replace")
    return {(line.strip() + ".exe").lower() for line in text.splitlines() if line.strip()}
