"""三月七（m7a）完整运行的任务开关：读、写它的 config.yaml。

为什么写配置而不是传 CLI 参数
------------------------------
三月七的「完整运行」（`m7a.exe main`）由它自己「任务」页的开关和刷新状态决定，
没有「只跑这几个任务」的命令行参数。这与 MAA 是同一个模型：
把用户勾选的开关写回引擎自己的配置，再启动引擎执行。

写回的约束
----------
- 只改下表里十个任务组对应的顶层布尔键，其余内容与注释逐字节保留（按行替换）。
- 写之前备份成 `config.yaml.bak-orch`，写临时文件后原子替换。
- 找不到键、值不是布尔、没有权限 → 抛 M7aConfigError，调用方不得启动任务。
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

# 任务组 id → (中文名, 对应的三月七配置键)。
# 按三月七 v2026.12.26 的任务页核对（module/task_catalog.py 的 TASKS 与
# module/overview/plan.py 的完整运行步骤）。
GROUPS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("daily_enable", "每日实训", ("daily_enable",)),
    ("power_enable", "清体力", ("power_enable",)),
    ("activity_enable", "活动", ("activity_enable",)),
    ("reward_enable", "日常领奖", ("reward_enable",)),
    ("fight_enable", "锄大地", ("fight_enable",)),
    ("echo_of_war_enable", "历战余响", ("echo_of_war_enable",)),
    ("currencywars_enable", "货币战争", ("currencywars_enable",)),
    ("weekly_divergent_enable", "差分宇宙 / 模拟宇宙", ("weekly_divergent_enable",)),
    (
        "forgottenhall_enable",
        "逐光拾金",
        ("forgottenhall_enable", "purefiction_enable", "apocalyptic_enable"),
    ),
    ("asset_manager_enable", "资产管理", ("asset_manager_enable",)),
)

GROUP_KEYS: dict[str, tuple[str, ...]] = {gid: keys for gid, _name, keys in GROUPS}
GROUP_NAMES: dict[str, str] = {gid: name for gid, name, _keys in GROUPS}
# 兜底清单里默认勾选的组（没有引擎配置可读时用）
DEFAULT_SELECTED = ("daily_enable", "power_enable")


class M7aConfigError(Exception):
    """配置读写失败；消息是给用户看的人话。"""


def is_group_id(value: str) -> bool:
    return value in GROUP_KEYS


def split_ids(tasks: list[str] | None) -> tuple[list[str], list[str]]:
    """把收到的 tasks 分成（合法开关组, 旧版 CLI 子任务 id）。"""
    valid: list[str] = []
    legacy: list[str] = []
    for item in tasks or []:
        text = str(item).strip()
        if not text:
            continue
        if text in GROUP_KEYS:
            if text not in valid:
                valid.append(text)
        elif text not in legacy:
            legacy.append(text)
    return valid, legacy


def config_path(exe: str | Path) -> Path:
    """三月七的用户配置路径：优先 `--status --json` 的 data_dir，其次 exe 旁 userdata。"""
    from .version import m7a_data_dir

    exe_path = Path(exe)
    try:
        data_dir = m7a_data_dir(exe_path)
    except Exception:  # noqa: BLE001
        data_dir = None
    if data_dir:
        return Path(data_dir) / "config.yaml"
    return exe_path.parent / "userdata" / "config.yaml"


def _load_yaml(path: Path) -> dict:
    try:
        import yaml
    except Exception as exc:  # noqa: BLE001
        raise M7aConfigError(f"缺少 YAML 解析库，无法读取 {path.name}：{exc}") from exc
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise M7aConfigError(_os_message(path, exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise M7aConfigError(f"{path.name} 不是合法的 YAML：{exc}") from exc
    if not isinstance(data, dict):
        raise M7aConfigError(f"{path.name} 结构不对（顶层不是对象）")
    return data


def read_switches(path: Path) -> dict[str, bool]:
    """读每个任务组的当前开关（多键组三个键都为 true 才算已勾选）。"""
    data = _load_yaml(path)
    result: dict[str, bool] = {}
    for gid, _name, keys in GROUPS:
        result[gid] = all(data.get(k) is True for k in keys)
    return result


def _os_message(path: Path, exc: OSError) -> str:
    if isinstance(exc, PermissionError) or "Permission denied" in str(exc):
        return (
            f"没有权限读写三月七配置 {path}。\n"
            "请关掉本程序，右键 →「以管理员身份运行」后重试。"
        )
    if isinstance(exc, FileNotFoundError):
        return f"找不到三月七配置文件：{path}。请确认三月七已安装并至少启动过一次。"
    return f"读写三月七配置失败：{exc}"


def _line_pattern(key: str) -> re.Pattern:
    # 顶层键：行首就是键名（无缩进），值为 true/false（大小写都认），后面可跟注释
    return re.compile(
        rf"^({re.escape(key)})(\s*:\s*)(true|false|[Tt]rue|[Ff]alse)(\s*(?:#.*)?)$"
    )


def apply_switches(path: Path, selected_ids: list[str]) -> str:
    """把选中的任务组写回配置：选中的键 true，其余组 false。返回写回说明。"""
    selected = [gid for gid in selected_ids if gid in GROUP_KEYS]
    desired: dict[str, bool] = {}
    for gid, _name, keys in GROUPS:
        on = gid in selected
        for key in keys:
            desired[key] = on

    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            text = handle.read()
    except OSError as exc:
        raise M7aConfigError(_os_message(path, exc)) from exc

    data = _load_yaml(path)
    missing = [key for key in desired if key not in data]
    if missing:
        raise M7aConfigError(
            "三月七配置里缺少任务开关：" + "、".join(missing)
            + "（可能是三月七版本变化）。为避免按错误的任务集合执行，本次不启动。"
        )

    lines = text.splitlines(keepends=True)
    replaced: set[str] = set()
    for index, line in enumerate(lines):
        body = line.rstrip("\r\n")
        ending = line[len(body) :]
        for key, value in desired.items():
            match = _line_pattern(key).match(body)
            if match:
                lines[index] = (
                    f"{match.group(1)}{match.group(2)}{'true' if value else 'false'}"
                    f"{match.group(4)}{ending}"
                )
                replaced.add(key)
                break
    not_found = [key for key in desired if key not in replaced]
    if not_found:
        raise M7aConfigError(
            "无法在三月七配置里定位任务开关：" + "、".join(not_found)
            + "（可能是版本变化）。为避免写坏配置，本次不启动。"
        )
    new_text = "".join(lines)

    # 基础自检：新文本能解析，且目标键的值与预期一致
    try:
        import yaml

        check = yaml.safe_load(new_text)
    except Exception as exc:  # noqa: BLE001
        raise M7aConfigError(f"写回后的配置无法解析，已放弃写入：{exc}") from exc
    if not isinstance(check, dict) or any(check.get(k) is not value for k, value in desired.items()):
        raise M7aConfigError("写回校验失败：任务开关的值与预期不一致，已放弃写入")

    backup = path.with_name(path.name + ".bak-orch")
    try:
        shutil.copy2(path, backup)
        tmp = path.with_name("." + path.name + ".tmp")
        tmp.write_text(new_text, encoding="utf-8", newline="")
        os.replace(tmp, path)
    except OSError as exc:
        raise M7aConfigError(_os_message(path, exc)) from exc

    on = [GROUP_NAMES[gid] for gid in selected]
    off = [name for gid, name, _keys in GROUPS if gid not in selected]
    return (
        "已写回三月七任务开关：开 = "
        + ("、".join(on) if on else "无")
        + "；关 = "
        + ("、".join(off) if off else "无")
        + f"（原配置备份为 {backup.name}）"
    )
