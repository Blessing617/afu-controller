"""三月七（m7a）完整运行的任务开关：读、写它的 config.yaml。

为什么按「开关」而不是 CLI 子任务
--------------------------------
三月七的「完整运行」（`m7a.exe main`）由它自己的配置决定做什么：三月七把完整运行
拆成二十来个步骤（兑换码、每周遗器清理、培养目标、查询支援实训、活动、历战余响、
清体力、合成自塑尘脂、余烬兑换、货币战争积分奖励、差分宇宙积分奖励、锄大地、
模拟宇宙 / 差分宇宙固定次数、混沌回忆、虚构叙事、末日幻影、三星光锥叠加、
日常领奖、每日实训……），每一步的准入开关都在 `config.yaml` 里。
本模块把三月七「任务」页和完整运行清单里的开关逐项列出，与手机端勾选项一一对应：
勾上的写 true，没勾的写 false；有依赖的子开关会自动带上它的总开关。

数据来源（开源仓库 moesnow/March7thAssistant，按本机 v2026.12.26 核对）：
- module/overview/plan.py：STEPS / STEP_NAMES / entry_state 的准入开关
- module/task_catalog.py：任务页十组任务与总开关
- module/settings_registry.py：任务页各子开关（reward_*、activity_*、daily_*、asset_* 等）

写回的约束
----------
- 只改下表里的顶层布尔键，其余内容与注释逐字节保留（按行替换）。
- 写之前备份成 `config.yaml.bak-orch`，写临时文件后原子替换。
- 找不到键、值不是布尔、没有权限 → 抛 M7aConfigError，调用方不得启动任务。
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

# (配置键, 手机端显示名, 依赖的总开关, 备注)
# 顺序按三月七「完整运行将执行」清单排列；兑换码 / 兑换类子项归在所属总开关下。
ITEMS: tuple[tuple[str, str, tuple[str, ...], str], ...] = (
    # ---- 清体力及其准备步骤（完整运行里都依赖 power_enable） ----
    ("power_enable", "清体力", (), "清体力总开关"),
    ("borrow_enable", "查询支援实训（使用支援角色）", ("power_enable",),
     "勾选会同时开启「清体力」总开关"),
    ("build_target_enable", "培养目标（读取培养目标）", ("power_enable",),
     "勾选会同时开启「清体力」总开关"),
    ("echo_of_war_enable", "历战余响", ("power_enable",),
     "勾选会同时开启「清体力」总开关"),
    ("break_down_level_four_relicset", "每周遗器清理（每周清理遗器）", ("power_enable",),
     "勾选会同时开启「清体力」总开关"),
    # ---- 每日实训 ----
    ("daily_enable", "每日实训", (), "每日实训总开关"),
    ("daily_material_enable", "每日实训 · 合成材料", ("daily_enable",),
     "勾选会同时开启「每日实训」"),
    ("daily_memory_one_enable", "每日实训 · 回忆一", ("daily_enable",),
     "勾选会同时开启「每日实训」"),
    # ---- 活动 ----
    ("activity_enable", "活动", (), "活动检测总开关"),
    ("activity_dailycheckin_enable", "活动 · 每日签到", ("activity_enable",),
     "勾选会同时开启「活动」"),
    ("activity_gardenofplenty_enable", "活动 · 花藏繁生", ("activity_enable",),
     "勾选会同时开启「活动」"),
    ("activity_realmofthestrange_enable", "活动 · 异器盈界", ("activity_enable",),
     "勾选会同时开启「活动」"),
    ("activity_planarfissure_enable", "活动 · 位面分裂", ("activity_enable",),
     "勾选会同时开启「活动」"),
    # ---- 日常领奖 ----
    ("reward_enable", "日常领奖", (), "奖励领取总开关"),
    ("reward_dispatch_enable", "日常领奖 · 委托", ("reward_enable",),
     "勾选会同时开启「日常领奖」"),
    ("reward_mail_enable", "日常领奖 · 邮件", ("reward_enable",),
     "勾选会同时开启「日常领奖」"),
    ("reward_assist_enable", "日常领奖 · 支援", ("reward_enable",),
     "勾选会同时开启「日常领奖」"),
    ("reward_quest_enable", "日常领奖 · 每日实训奖励", ("reward_enable",),
     "勾选会同时开启「日常领奖」"),
    ("reward_srpass_enable", "日常领奖 · 无名勋礼", ("reward_enable",),
     "勾选会同时开启「日常领奖」"),
    ("reward_redemption_code_enable", "日常领奖 · 兑换码", ("reward_enable",),
     "完整运行清单里的「兑换码」；勾选会同时开启「日常领奖」"),
    ("reward_achievement_enable", "日常领奖 · 成就", ("reward_enable",),
     "勾选会同时开启「日常领奖」"),
    ("reward_message_enable", "日常领奖 · 短信", ("reward_enable",),
     "勾选会同时开启「日常领奖」"),
    # ---- 周常 / 日常玩法 ----
    ("fight_enable", "锄大地", (), "按配置路线运行"),
    ("currencywars_enable", "货币战争积分奖励", (), "每周积分"),
    ("weekly_divergent_enable", "差分宇宙积分奖励", (), "每周积分"),
    ("universe_enable", "模拟宇宙 / 差分宇宙固定次数", (), "跑哪一个由三月七的类别设置决定"),
    ("forgottenhall_enable", "混沌回忆", (), "逐光拾金"),
    ("purefiction_enable", "虚构叙事", (), "逐光拾金"),
    ("apocalyptic_enable", "末日幻影", (), "逐光拾金"),
    # ---- 资产管理 ----
    ("asset_manager_enable", "资产管理", (), "资产管理总开关"),
    ("asset_self_molding_resin_enable", "资产管理 · 合成自塑尘脂", ("asset_manager_enable",),
     "勾选会同时开启「资产管理」"),
    ("asset_ember_special_pass_enable", "资产管理 · 余烬兑换 · 星轨专票", ("asset_manager_enable",),
     "勾选会同时开启「资产管理」"),
    ("asset_ember_regular_pass_enable", "资产管理 · 余烬兑换 · 星轨通票", ("asset_manager_enable",),
     "勾选会同时开启「资产管理」"),
    ("asset_ember_tracks_of_destiny_enable", "资产管理 · 余烬兑换 · 命运的足迹", ("asset_manager_enable",),
     "勾选会同时开启「资产管理」"),
    ("asset_lc3_star_superimpose_enable", "资产管理 · 三星光锥叠加", ("asset_manager_enable",),
     "勾选会同时开启「资产管理」"),
)

SWITCH_KEYS: tuple[str, ...] = tuple(item[0] for item in ITEMS)
SWITCH_NAMES: dict[str, str] = {key: name for key, name, _p, _n in ITEMS}
PARENTS: dict[str, tuple[str, ...]] = {key: parents for key, _n, parents, _note in ITEMS}
NOTES: dict[str, str] = {key: note for key, _n, _p, note in ITEMS}

# 手机界面分组（与三月七任务页 / 完整运行清单的分组一致）
_GROUP_KEYS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("清体力及准备", ("power_enable", "borrow_enable", "build_target_enable",
                      "echo_of_war_enable", "break_down_level_four_relicset")),
    ("每日实训", ("daily_enable", "daily_material_enable", "daily_memory_one_enable")),
    ("活动", ("activity_enable", "activity_dailycheckin_enable",
              "activity_gardenofplenty_enable", "activity_realmofthestrange_enable",
              "activity_planarfissure_enable")),
    ("日常领奖", ("reward_enable", "reward_dispatch_enable", "reward_mail_enable",
                  "reward_assist_enable", "reward_quest_enable", "reward_srpass_enable",
                  "reward_redemption_code_enable", "reward_achievement_enable",
                  "reward_message_enable")),
    ("玩法", ("fight_enable", "currencywars_enable", "weekly_divergent_enable",
              "universe_enable", "forgottenhall_enable", "purefiction_enable",
              "apocalyptic_enable")),
    ("资产管理", ("asset_manager_enable", "asset_self_molding_resin_enable",
                  "asset_ember_special_pass_enable", "asset_ember_regular_pass_enable",
                  "asset_ember_tracks_of_destiny_enable",
                  "asset_lc3_star_superimpose_enable")),
)
GROUP_OF: dict[str, str] = {
    key: group for group, keys in _GROUP_KEYS for key in keys
}


class M7aConfigError(Exception):
    """配置读写失败；消息是给用户看的人话。"""


def is_switch_id(value: str) -> bool:
    return value in SWITCH_NAMES


def split_ids(tasks: list[str] | None) -> tuple[list[str], list[str]]:
    """把收到的 tasks 分成（合法开关, 旧版 CLI 子任务 id / 未知值）。"""
    valid: list[str] = []
    legacy: list[str] = []
    for item in tasks or []:
        text = str(item).strip()
        if not text:
            continue
        if text in SWITCH_NAMES:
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
        with path.open("r", encoding="utf-8", newline="") as handle:
            text = handle.read()
        data = yaml.safe_load(text)
    except OSError as exc:
        raise M7aConfigError(_os_message(path, exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise M7aConfigError(f"{path.name} 不是合法的 YAML：{exc}") from exc
    if not isinstance(data, dict):
        raise M7aConfigError(f"{path.name} 结构不对（顶层不是对象）")
    return data


def read_switches(path: Path) -> dict[str, bool]:
    """读每一项开关的当前值（按 config.yaml 的实际布尔值）。"""
    data = _load_yaml(path)
    return {key: data.get(key) is True for key in SWITCH_KEYS}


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


def desired_values(selected_ids: list[str]) -> dict[str, bool]:
    """手机勾选 → 每个开关的目标值。空选择 = 全部关闭；子项勾上会自动打开依赖的总开关。"""
    selected = {item for item in selected_ids if item in SWITCH_NAMES}
    desired = {key: key in selected for key in SWITCH_KEYS}
    for key in list(selected):
        for parent in PARENTS[key]:
            desired[parent] = True
    return desired


def apply_switches(path: Path, selected_ids: list[str]) -> str:
    """把手机上的勾选写回配置，返回写回说明。

    选中项写 true，未选中项写 false（包括一个都没选的情况：完整运行不会做任何事）。
    """
    selected = [item for item in selected_ids if item in SWITCH_NAMES]
    desired = desired_values(selected)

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

    on = [SWITCH_NAMES[key] for key in SWITCH_KEYS if desired[key]]
    off = [SWITCH_NAMES[key] for key in SWITCH_KEYS if not desired[key]]
    return (
        "已按手机勾选写回三月七任务开关：开 = "
        + ("、".join(on) if on else "无")
        + "；关 = "
        + ("、".join(off) if off else "无")
        + f"（共 {len(SWITCH_KEYS)} 项，原配置备份为 {backup.name}）"
    )
