"""版本 → 调用方式 的兼容矩阵。

为什么需要它
------------
三个工具的命令行参数、日志判据、数据目录都曾经「只写死一份」。
三月七 v2026.11 把运行记录从安装目录旁的 logs/runs 挪到 userdata/logs/runs，
旧代码就再也读不到记录——这类断裂每升级一次都可能发生。

矩阵只描述「怎么调用、看什么判据」，不描述引擎内部行为。
工具大版本更新后，理论上只需要改这里的一行。
"""

from __future__ import annotations

import re

# 版本号解析：允许 6.23.2 / v2026.11.30 / 0.67.0.0
_VER = re.compile(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?")


def parse_version(text: str) -> tuple[int, ...]:
    """把版本串变成可比较的元组；解析不出来返回空元组。"""
    m = _VER.search(str(text or ""))
    if not m:
        return ()
    parts = [int(g) for g in m.groups() if g is not None]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


# 每档区间的 min 是「已验证的最低版本」，max 为 None 表示没有上限。
# done / log 这些字段按工具实际行为填写，注释里写清依据。
MATRIX: dict[str, list[dict]] = {
    "maa": [
        {
            "min": "6.21.0",
            "max": None,
            "label": "MAA 6.21+（远程控制协议）",
            # 远程控制端点由 MAA 自己反向轮询我们，不需要启动参数
            "launch": [],
            "config": "config/gui.new.json",
        },
    ],
    "bettergi": [
        {
            "min": "0.66.0",
            "max": None,
            "label": "BetterGI 0.66+",
            "args": ["--startOneDragon"],
            "log": "log/better-genshin-impact{date}.log",
            "done": "一条龙和配置组任务结束",
        },
    ],
    "m7a": [
        {
            "min": "2026.10.0",
            "max": None,
            "label": "三月七 v2026.10+（userdata 布局）",
            # 固定启动「完整运行」（main）；任务开关由 m7a_config 写回 config.yaml
            "args": ["main", "--after-finish", "None", "--detach", "--json"],
            "data_layout": "status",   # 运行记录目录从 --status 的 data_dir 推导
        },
    ],
}


def resolve(tool: str, version: str) -> dict:
    """返回该版本适用的调用方式与兼容状态。

    返回 dict：status ∈ supported / untested / too_old / unknown，
    entry 是命中的那一档（没有版本时取最后一档），message 是给用户看的一句话。
    """
    rows = MATRIX.get(tool) or []
    if not rows:
        return {"status": "unknown", "entry": {}, "label": "", "message": ""}

    parsed = parse_version(version)
    if not parsed:
        return {
            "status": "unknown",
            "entry": rows[-1],
            "label": rows[-1].get("label", ""),
            "message": "版本未知，按最新一档调用；若失败请先确认工具版本",
        }

    supported = [r for r in rows if parse_version(r["min"]) <= parsed]
    if not supported:
        lowest = rows[0]["min"]
        return {
            "status": "too_old",
            "entry": rows[0],
            "label": rows[0].get("label", ""),
            "message": f"当前版本 {version} 过旧，请升级到 {lowest} 或更高",
        }

    entry = supported[-1]
    upper = entry.get("max")
    if upper and parsed > parse_version(upper):
        return {
            "status": "untested",
            "entry": entry,
            "label": entry.get("label", ""),
            "message": f"未验证版本 {version}，按 {entry.get('label', '')} 调用，可能失败",
        }
    return {"status": "supported", "entry": entry, "label": entry.get("label", ""), "message": ""}
