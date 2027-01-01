# 设计：怎么做，以及为什么这么选

## 1. 终态来源与持久化

**现状**：`TaskRunner` 只有内存状态；`finish()` 不知道是谁让它结束的；
`stop_current` 把定时重置、任务链停止、用户点击都写成 `error="用户停止"`。

**方案**：

- `TaskRun` 增加 `end_source`（枚举字符串）与 `end_reason`（人话原因）；
  `TaskRunner.finish(run, state, *, source=..., reason/error=...)` 写入。
  来源取值：`engine`、`user_stop`、`schedule_reset`、`chain_stop`、`stalled`、`timeout`、`exception`。
- `stop_current(source="user_stop", reason="用户停止")` 由调用方传来源：
  `/api/tasks/stop` → 用户；`scheduler.reset_environment` → 定时重置；`orchestrator` → 任务链停止。
- 监督循环把卡死判定的来源记为 `stalled`，超时记为 `timeout`，引擎正常回报终态记为 `engine`。
- 每次 `finish` 把 `run.to_dict()` 写到 `DATA_DIR/runs/<run_id>.json`（先写 `.tmp` 再替换）；
  只保留最近若干份（例如 200 份），防止无限增长。
- 启动时加载最近若干条历史记录到 `TaskRunner._history`，`/api/tasks/current` 的 history 包含它们；
  手机端直接显示 `end_source` 对应的人话与 `error`。

**为什么不做日志文件**：运行记录本来就是结构化数据，手机端与排查都要按字段读；
以 JSON 落盘与现有 API 形状一致，改动最小。

## 2. 「读不到进展来源」不等于「没有进展」

**现状**：`StallWatch.verdict()` 只看「距上次 progress 多久」。
三个会话都只在读到日志行时才 `progress()`，读不到就是永远无进展。
`resolve_runs_dir`/`_active_log`/`asst_log_path` 在找不到时只是返回一个不存在的路径。

**方案**：

- `PollResult` 增加 `progress_observable: bool = True`。
- 每个会话给出自己的可读性判断：
  - `M7aSession`：运行记录文件或本次运行日志文件确实存在且可读 → 可观测；
    运行记录都读不到且日志也不存在时 → 不可观测（同时它仍会读 `--status` 的 active_run 确认进程在跑）。
  - `BgiSession`：当天日志候选路径都找不到且 BetterGI 进程仍在 → 不可观测。
  - `MaaSession`：`asst.log` 不可读且心跳仍在线 → 不可观测。
- `supervise()`：当 `progress_observable` 为 False 时不调用 `_stall.verdict()` 判 NO_START/STALLED；
  只保留绝对兜底（6 小时）。首次发现不可观测时写一条日志：
  「无法读取进度的来源（路径），已降级为按进程存活/心跳判定」；恢复可读后再写一条恢复日志。
- 引擎进程明确退出且无完成标志时，仍按失败结束（这是引擎终态证据，不是卡死推断）。

**为什么这样安全**：降级后仍有 6 小时兜底与进程退出判定，不会无限挂着；
同时不会因为一次工具升级改了日志名就把正常任务停掉并清空进程。

## 3. 连接解耦

服务端现有架构已经是后台线程，不需要改成连接驱动；本次做三件事：

- 补服务端测试：任务运行中删除/关闭 WebSocket 客户端、断开 HTTP 连接后，
  `RUNNER.current()` 不变、状态仍为 running、进程未被清理。
- 手机端：开始请求返回前超时后，重试同一个开始请求应拿到当前运行中的任务（见下）。
- `/api/tasks/{game}/run`：若已有任务在运行且同 game，返回 409 的策略保持不变吗？
  规格要求「开始请求超时后重试返回当前正在运行的那个任务」。
  改为：已有任务运行中时，若它与本次请求的 game 相同且来源仍是当前请求对应的任务，返回 200 + 当前任务；
  否则仍返回 409 busy。这样客户端超时重试不会看到误报的错误，也不会产生第二个任务。
  客户端超时时间（`callTimeout = 20s`）不改；后端启动仍是同步 precheck，只在返回体上做幂等。

## 4. 星铁：完整运行与任务开关

**启动参数**：固定 `main`：
`m7a.exe main --after-finish None --detach --json`。
`compat.py` 的 m7a 矩阵里记录 `args`；`run_daily` 的默认任务 ID 改为 `main`，标题改为「星铁·完整运行」。
不再循环执行多个 CLI 任务 id。

**任务选项（capability）**：星铁的 `_m7a_tasks` 不再跑 `m7a --list`，而是返回固定矩阵的 10 组：
id 直接用配置键组（如 `daily_enable`、`power_enable`、`forgottenhall_enable+purefiction_enable+apocalyptic_enable`），
name 为任务页中文名，并附说明「写入三月七任务开关」。
版本矩阵按 m7a 版本命中；低于已核对版本（v2026.12.26）仍使用同一组键，
但日志注明「未验证版本」；任务页/键不存在时写回阶段会拒绝启动。

**写回配置**：新增 `server/app/engine/m7a_config.py`：

- 先 `m7a.exe --status --json` 取 `config_file`（权威路径，userdata 布局），回退到 exe 旁 `userdata/config.yaml`。
- 用 PyYAML 读取校验当前布尔值；写入采用**逐行顶层键替换**：只把匹配 `^<key>:\s*(true|false)\b` 的行改成目标值，
  其余行（注释、缩进、列表、其他键）逐字节保留；若目标键不存在或不是布尔值则报 `ApplyError`，不写文件。
- 写前把原文件复制成 `config.yaml.bak-orch`；写临时文件后 `os.replace` 原子替换。
- 失败时抛出可读中文原因（权限、文件缺失、解析失败），上层 `_execute` 在启动前失败并结束为 failed，不启动 m7a。
- 不传勾选项时不碰配置。

**旧值迁移**：`_execute` 对星铁收到的 tasks 做白名单过滤：只接受矩阵里的配置键组；
其他（`routine`、`daily`、`power`、`main` 等旧 CLI id）一律丢弃并在任务日志写明忽略；
过滤后为空 = 未指定。

**任务链**：链步骤的 tasks 同理，星铁步骤只传开关键组；旧的 `routine` 被忽略。
App 端 `start(game)` 的合并逻辑不改，但星铁选项列表来自新的 capability。

**不做**：在阿福里改 `full_run_order` 或细项；顺序仍在三月七 GUI 的「调整顺序」里设置。

## 5. 验证方式

- 纯单元测试：结束来源写入、runs 落盘与重启加载、不可观测降级、断连不停任务、幂等开始、
  开关写回（选中/未选/旧 id/配置不可写/保留注释）。
- 真机：电脑端启动服务（`dist/阿福代肝控制器/阿福代肝控制器.exe` 对应目录或开发模式），
  手机已连接（当前 `adb devices` 显示 unauthorized，需要用户在手机上点「允许调试」）。
  用 ADB 看 logcat、`adb shell am force-stop` 杀 App、开关飞行模式模拟断连；
  确认任务继续运行、进程不关、重连后显示运行中。
- 三月七：用真实 `F:\星穹铁道\March7thAssistant_full\userdata\config.yaml` 的副本验证写回结果，
  再以 m7a `--status --json` 核对开关；真正启动任务会操作游戏，需用户确认后执行。
