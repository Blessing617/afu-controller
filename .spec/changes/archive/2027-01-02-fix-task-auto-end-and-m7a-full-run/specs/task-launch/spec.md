# Delta：task-launch

## MODIFIED Requirements

### Requirement: 三个游戏页各自一键启动

系统 SHALL 提供明日方舟、原神、星穹铁道 三个页面，每页一个「开始」按钮，点击后触发该游戏对应的一条龙流程。

#### Scenario: 启动原神一条龙

- GIVEN 已探测到 BetterGI 与《原神》且电脑未锁屏
- WHEN 用户在原神页点击「开始」
- THEN 电脑端先结束残留的 BetterGI 进程，再以管理员权限启动 `BetterGI.exe --startOneDragon`
- AND 页面进入「运行中」状态

#### Scenario: 启动星铁完整运行

- GIVEN 已探测到三月七小助手且电脑未锁屏
- WHEN 用户在星穹铁道页点击「开始」且至少勾选了一项任务
- THEN 电脑端先按勾选写回三月七的任务开关，再以管理员权限启动一次 `m7a.exe main --after-finish None --detach --json`
- AND 由三月七按写回后的开关与刷新状态执行本次完整运行
- AND 页面进入「运行中」状态

#### Scenario: 启动方舟一键长草

- GIVEN MAA 已配置远程控制端点且电脑端服务在线
- WHEN 用户在明日方舟页点击「开始」
- THEN 电脑端向 MAA 下发 `LinkStart` 任务
- AND 页面进入「运行中」状态

## ADDED Requirements

### Requirement: 星铁完整运行的任务开关

系统 SHALL 在星铁页与编排步骤里提供与三月七「任务」页及其「完整运行将执行」清单一致的逐项任务开关，
使三月七完整运行实际只执行手机端勾选的任务。手机上的勾选 SHALL 是三月七任务开关的唯一依据。

开关清单（按三月七 v2026.12.26 的 `module/overview/plan.py`、`module/task_catalog.py`、
`module/settings_registry.py` 核对，共 35 项，id 即三月七配置键）：

| 分组 | 手机端勾选项（配置键） |
|---|---|
| 清体力及其准备步骤 | 清体力（`power_enable`）、查询支援实训（`borrow_enable`）、培养目标（`build_target_enable`）、历战余响（`echo_of_war_enable`）、每周遗器清理（`break_down_level_four_relicset`） |
| 每日实训 | 每日实训（`daily_enable`）、合成材料（`daily_material_enable`）、回忆一（`daily_memory_one_enable`） |
| 活动 | 活动（`activity_enable`）、每日签到（`activity_dailycheckin_enable`）、花藏繁生（`activity_gardenofplenty_enable`）、异器盈界（`activity_realmofthestrange_enable`）、位面分裂（`activity_planarfissure_enable`） |
| 日常领奖 | 日常领奖（`reward_enable`）、委托（`reward_dispatch_enable`）、邮件（`reward_mail_enable`）、支援（`reward_assist_enable`）、每日实训奖励（`reward_quest_enable`）、无名勋礼（`reward_srpass_enable`）、兑换码（`reward_redemption_code_enable`）、成就（`reward_achievement_enable`）、短信（`reward_message_enable`） |
| 玩法 | 锄大地（`fight_enable`）、货币战争积分奖励（`currencywars_enable`）、差分宇宙积分奖励（`weekly_divergent_enable`）、模拟宇宙 / 差分宇宙固定次数（`universe_enable`）、混沌回忆（`forgottenhall_enable`）、虚构叙事（`purefiction_enable`）、末日幻影（`apocalyptic_enable`） |
| 资产管理 | 资产管理（`asset_manager_enable`）、合成自塑尘脂（`asset_self_molding_resin_enable`）、余烬兑换·星轨专票（`asset_ember_special_pass_enable`）、余烬兑换·星轨通票（`asset_ember_regular_pass_enable`）、余烬兑换·命运的足迹（`asset_ember_tracks_of_destiny_enable`）、三星光锥叠加（`asset_lc3_star_superimpose_enable`） |

写回规则：

- 传入勾选项时，选中的键 SHALL 置为 `true`，清单里**其余所有键 SHALL 置为 `false`**；
  清单外的配置键 MUST NOT 被改动（`borrow_character_enable`、`full_run_order`、副本、次数、难度、队伍等）。
- 勾选带依赖的子项时，SHALL 自动把它的总开关置为 `true`：
  查询支援实训 / 培养目标 / 历战余响 / 每周遗器清理 → 清体力；
  活动各子项 → 活动；日常领奖各子项（含兑换码）→ 日常领奖；
  合成材料 / 回忆一 → 每日实训；资产管理各子项 → 资产管理。日志 SHALL 说明哪些总开关被一并开启。
- **一个都不勾选**时：SHALL 先把清单里全部开关写为 `false`，再拒绝启动并提示「没有勾选任何星铁任务」；
  不得启动 `m7a.exe`，不得产生「按旧配置全跑」的任务。
- 写回只改目标布尔键对应的值，保留其余内容与注释；写入前备份 `config.yaml.bak-orch`，原子替换；
  写回失败时 SHALL NOT 启动任务并说明原因。
- 旧版保存的 CLI 子任务 ID（`daily`、`routine`、`power`、`main` 等）SHALL NOT 再被当作 CLI 参数逐个执行；
  读到这些旧值 SHALL 视为未指定，若因此没有任何有效勾选，按「一个都不勾选」处理，并在提示里注明旧值已忽略。
- 完整运行的先后顺序仍由三月七自己的 `full_run_order` 决定；副本、次数、难度等非开关设置仍由三月七自己的界面管理。

#### Scenario: 一个都不勾选

- GIVEN 用户在阿福星铁页没有勾选任何任务
- WHEN 用户点「开始」
- THEN 电脑端把 35 项开关全部写为 `false`（其余配置不变，写前备份）
- THEN 拒绝启动并提示「没有勾选任何星铁任务…」
- AND 不启动 `m7a.exe`，不产生任务记录
- AND 打开三月七界面时这些项显示「未开启」

#### Scenario: 只勾选清体力

- GIVEN 用户在阿福星铁页只勾选「清体力」
- WHEN 点击「开始」
- THEN `power_enable` 写为 true；`borrow_enable`、`build_target_enable`、`echo_of_war_enable`、`break_down_level_four_relicset` 及其它 30 项写为 false
- AND 以 `m7a.exe main --after-finish None --detach --json` 启动一次完整运行
- AND 任务日志写明写回的开关与完整运行命令

#### Scenario: 勾选子项自动带总开关

- GIVEN 用户勾选「查询支援实训」与「日常领奖 · 兑换码」，没有单独勾「清体力」「日常领奖」
- WHEN 点击「开始」
- THEN `borrow_enable` 与 `reward_redemption_code_enable` 为 true
- AND 自动把 `power_enable` 与 `reward_enable` 置为 true
- AND 日志说明「查询支援实训」依赖「清体力」、「兑换码」依赖「日常领奖」
- AND 其余子项（如委托、邮件、培养目标）为 false

#### Scenario: 活动只开子项

- GIVEN 用户只勾选「活动 · 每日签到」
- WHEN 写回配置
- THEN `activity_enable` 与 `activity_dailycheckin_enable` 为 true
- AND 花藏繁生、异器盈界、位面分裂为 false

#### Scenario: 配置写不进去

- GIVEN 三月七配置文件不可写或缺少某个开关键
- WHEN 用户勾选了任务并点击「开始」
- THEN 任务不启动，手机提示原因（例如需要管理员权限或版本变化）
- AND 原配置保持不变

#### Scenario: 旧任务链里的日常

- GIVEN 保存的任务链里星铁步骤仍是旧值 `routine`
- WHEN 用户点击星铁页「开始」或运行该任务链的星铁步骤
- THEN 电脑端忽略旧值，并按「没有勾选任何任务」处理：全部开关写 false 后拒绝启动
- AND 提示里写明「旧子任务 routine 已忽略」

#### Scenario: 任务标题与界面

- GIVEN 用户打开 App 的星穹铁道页
- WHEN 页面显示标题与任务选项
- THEN 标题显示「完整运行」而不是「日常」
- AND 任务选项源自三月七配置里的 35 项实际开关，按当前值显示是否已勾选，并注明依赖的总开关
