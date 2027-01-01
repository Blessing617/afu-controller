# task-launch

## Purpose

从手机上一键发起对应游戏的一条龙，并让用户清楚看到它是「在跑」「成功了」还是「失败了/自己停的」。

## Requirements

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

### Requirement: 前台任务互斥

系统 SHALL 保证同一时刻最多只有一个「占用前台键鼠」的任务在运行。

#### Scenario: 运行中重复点击

- GIVEN 已有任务正在运行
- WHEN 用户再次点击任意游戏页的「开始」
- THEN 电脑端拒绝启动新任务
- AND APP 提示「已有任务在运行」并显示当前任务

#### Scenario: 任务结束后可再次启动

- GIVEN 上一个任务已结束（成功、失败或用户停止）
- WHEN 用户点击「开始」
- THEN 允许启动新任务

### Requirement: 任务状态回传

系统 SHALL 把任务状态（排队 / 运行中 / 成功 / 失败 / 用户停止）回传给 APP，并保留可查看的执行记录。

#### Scenario: 任务成功

- GIVEN 任务正在运行
- WHEN 引擎报告成功（星铁退出码 0、原神日志出现一条龙完成、MAA 回报 SUCCESS）
- THEN APP 显示「成功」并记录耗时与结束时间

#### Scenario: 任务失败

- GIVEN 任务运行中发生失败
- WHEN 引擎报告失败或超过该任务的超时时间
- THEN APP 显示「失败」并给出可读原因
- AND 保留日志尾部供查看

#### Scenario: 用户主动停止

- GIVEN 任务正在运行
- WHEN 用户在 APP 点击「停止」
- THEN 电脑端终止该任务
- AND 状态记为「用户停止」，不算作失败

### Requirement: 启动前置检查

系统 SHALL 在启动任务前检查必要前置条件，不满足时拒绝启动并说明原因。

#### Scenario: 电脑锁屏

- GIVEN 电脑处于锁屏状态
- WHEN 用户点击「开始」
- THEN 拒绝启动并提示「请先在电脑上解锁」

#### Scenario: 工具未就绪

- GIVEN 对应工具或游戏路径未探测到
- WHEN 用户点击「开始」
- THEN 拒绝启动并提示「未找到 XXX，请先在设置中指定路径」

### Requirement: 运行期窗口焦点管理

系统 SHALL 在任务运行前把目标游戏窗口切到前台，并把其它自动化工具的窗口最小化，避免它们与游戏抢焦点。
窗口激活 SHALL 使用能绕过 Windows 前台锁的方式（附加输入队列），而不是仅调用 `SetForegroundWindow`。

#### Scenario: 多个工具窗口同时在

- GIVEN MAA、MuMu、BetterGI 等多个窗口都在前台
- WHEN 启动星铁任务
- THEN 系统把星铁窗口切到前台成功
- AND 其它工具窗口被最小化
- AND 引擎不再报「无法切换界面 / Failed to set window foreground」

#### Scenario: 只有游戏窗口

- GIVEN 没有其它工具窗口
- WHEN 启动任务
- THEN 直接激活游戏窗口并继续

### Requirement: 方舟启动就绪与失败自动重试

系统 SHALL 在启动方舟任务前确认模拟器**真正就绪**（安卓系统已启动且 adb 端口可连接），
SHALL NOT 以固定等待秒数代替就绪判定。
系统 SHALL 在一次启动尝试失败后自动重试，整个启动序列最多尝试两次，全程无需用户再次点击。

#### Scenario: 模拟器冷启动

- GIVEN MAA 不在线且 MuMu 实例未启动
- WHEN 用户点击方舟页「开始」
- THEN 电脑端先启动模拟器并轮询就绪状态，最长等待 120 秒
- AND 等待期间任务日志说明当前在等什么
- AND 在就绪之前不启动 MAA

#### Scenario: MAA 启动后立即退出

- GIVEN 模拟器已就绪且电脑端已启动 MAA.exe
- WHEN MAA 进程在从未上线的情况下退出
- THEN 本次尝试判定为失败，并记录退出这一事实
- AND 不进入「等待 MAA 上线」的长超时

#### Scenario: 第一次失败后自动重试

- GIVEN 第一次启动尝试失败（模拟器未就绪、MAA 启动即退出、或 MAA 未上线）
- WHEN 失败被判定
- THEN 电脑端清理 MAA 残留进程，保留已就绪的模拟器
- AND 自动进行第二次尝试，任务日志写明「第 2 次尝试」
- AND 第二次成功后任务继续执行，不向用户报告失败

#### Scenario: 两次都失败

- GIVEN 两次启动尝试均失败
- WHEN 任务进入终态
- THEN 任务标记为失败
- AND 错误信息说明卡在哪一步（模拟器未就绪 / MAA 启动即退出 / MAA 未上线）
- AND 手机上能看到该原因，而不是只有「MAA 未能上线」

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
