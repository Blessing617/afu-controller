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
- WHEN 用户在星穹铁道页点击「开始」
- THEN 电脑端以管理员权限启动一次 `m7a.exe main --after-finish None --detach --json`
- AND 由三月七按它自己的「任务」页开关与刷新状态执行本次完整运行
- AND 页面进入「运行中」状态

#### Scenario: 启动方舟一键长草

- GIVEN MAA 已配置远程控制端点且电脑端服务在线
- WHEN 用户在明日方舟页点击「开始」
- THEN 电脑端向 MAA 下发 `LinkStart` 任务
- AND 页面进入「运行中」状态

## ADDED Requirements

### Requirement: 星铁完整运行的任务开关

系统 SHALL 在星铁页与编排步骤里提供与三月七「任务」页开关一致的勾选项，
使星铁完整运行实际执行用户勾选的任务。勾选项 SHALL 与三月七配置里完整运行的准入开关对应，
选中后 SHALL 在启动之前把对应开关写回三月七的用户配置（`config.yaml`），再启动一次完整运行。

勾选项与三月七配置键的对应关系（按三月七 v2026.12.26 的任务页核对）：

| 勾选项 | 三月七配置键 |
|---|---|
| 每日实训 | `daily_enable` |
| 清体力 | `power_enable` |
| 活动 | `activity_enable` |
| 日常领奖 | `reward_enable` |
| 锄大地 | `fight_enable` |
| 历战余响 | `echo_of_war_enable` |
| 货币战争 | `currencywars_enable` |
| 差分宇宙 / 模拟宇宙 | `weekly_divergent_enable` |
| 逐光拾金（混沌回忆 / 虚构叙事 / 末日幻影） | `forgottenhall_enable`、`purefiction_enable`、`apocalyptic_enable` |
| 资产管理 | `asset_manager_enable` |

写回规则：

- 传入勾选项时，选中的任务 SHALL 置为 `true`，其余上表里的开关置为 `false`；
  表外的配置键 MUST NOT 被改动（例如 `borrow_enable`、`full_run_order`、副本与奖励子项保持原样）。
- 未传任何勾选项时 SHALL NOT 改写三月七配置，直接按三月七当前开关执行完整运行。
- 写回 SHALL 只改目标布尔键对应的值，保留其余内容与注释；写入前备份，写入失败时 SHALL NOT 启动任务并说明原因。
- 旧版保存的星铁 CLI 子任务 ID（如 `daily`、`routine`、`power`、`main`）SHALL NOT 再被当作 CLI 参数逐个执行；
  读到这些旧值时 SHALL 视为「未指定」，按三月七当前开关执行完整运行，并在日志中注明。
- 完整运行内部的任务先后顺序仍由三月七自己的 `full_run_order` 决定，本程序不提供顺序调整。

#### Scenario: 只勾选两项开始

- GIVEN 用户在阿福星铁页勾选了「每日实训」与「清体力」
- WHEN 用户点击「开始」
- THEN 电脑端先把 `daily_enable` 与 `power_enable` 写为 `true`，其余八个总开关写为 `false`
- AND 以 `m7a.exe main --after-finish None --detach --json` 启动一次完整运行
- AND 任务日志写明写回了哪些开关、启动了完整运行
- AND 不逐个执行 `daily`、`power` 等 CLI 子任务

#### Scenario: 一个都不勾选

- GIVEN 用户没有在阿福里选择任何星铁任务
- WHEN 用户点击「开始」
- THEN 三月七配置文件保持不变
- AND 按三月七当前的任务开关执行完整运行

#### Scenario: 配置写不进去

- GIVEN 三月七配置文件不可写或找不到
- WHEN 用户勾选了任务并点击「开始」
- THEN 任务不启动，手机提示原因（例如需要管理员权限或文件缺失）
- AND 不出现「用户以为只跑日常，实际跑了完整运行全部任务」的情况

#### Scenario: 旧任务链里的日常

- GIVEN 保存的任务链里星铁步骤仍是旧值 `routine`
- WHEN 用户点击星铁页「开始」或运行该任务链的星铁步骤
- THEN 电脑端忽略旧值，按三月七当前开关启动完整运行
- AND 日志注明「旧子任务 routine 已忽略，按完整运行执行」

#### Scenario: 勾选项中有一组多开关

- GIVEN 用户勾选了「逐光拾金」
- WHEN 电脑端写回配置
- THEN `forgottenhall_enable`、`purefiction_enable`、`apocalyptic_enable` 都置为 `true`
- AND 未勾选时三者都置为 `false`

#### Scenario: 任务标题与界面

- GIVEN 用户打开 App 的星穹铁道页
- WHEN 页面显示标题与任务选项
- THEN 标题显示「完整运行」而不是「日常」
- AND 任务选项与三月七「任务」页的十组开关一致，并标注来自三月七配置
