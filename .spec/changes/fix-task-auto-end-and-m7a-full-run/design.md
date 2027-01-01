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

## 4. 星铁：完整运行与逐项任务开关

**启动参数**：固定 `main`：`m7a.exe main --after-finish None --detach --json`。
`compat.py` 的 m7a 矩阵里记录 `args`；`m7a.TASK_ID = "main"`，标题「星铁·完整运行」。
不再循环执行多个 CLI 任务 id。

**任务选项（capability）**：三月七的完整运行由 `module/overview/plan.py` 的 STEPS 定义，
每一步的准入开关在 `config.yaml`；任务页的子开关来自 `module/settings_registry.py`。
`m7a_config.ITEMS` 把这 35 个布尔开关逐项列出（id 即配置键），`_m7a_tasks` 读三月七配置后
按每项当前值给出 `enabled`，并附依赖说明。旧版 `m7a --list` 的 CLI 子任务列表不再使用。

**写回语义（手机勾选 = 唯一依据）**：

- `desired_values(selected)`：清单内每个键 = 是否被勾选；若勾选了带依赖的子项，
  把其总开关（父键）一并置 true（`ITEMS` 的 parents）。
- 选中项 true、其余（含未选中的子项与总开关）全部 false；清单外的键一律不动。
- 一个都没勾选：写回全 false，然后由 `start_single` 抛 `PrecheckError("no_tasks")` 拒绝启动，
  不创建 TaskRun、不启动 m7a、不触发清理。旧 CLI id 视为未指定，若因此为空同样按全关处理。
- 写回在 `_execute` 启动 m7a 之前；失败则不启动并记 failed（exception）。

**写回实现**（`server/app/engine/m7a_config.py`）：
`--status --json` 的 data_dir → `config.yaml`；PyYAML 读取校验；逐行替换顶层布尔键（保留注释与其余行），
自检解析后写备份 `config.yaml.bak-orch` + 临时文件原子替换。缺键/不可读/不可写 → `M7aConfigError`。
（实测该目录普通权限不可写，所以桌面端必须以管理员身份运行；非管理员时按「写回失败不启动」处理。）

**不在阿福里的**：副本/次数/难度/队伍/顺序等非布尔设置，仍由三月七自己的界面管理；
阿福只接管 35 个任务开关。

## 5. 验证方式

- 纯单元测试：结束来源写入、runs 落盘与重启加载、不可观测降级、断连不停任务、幂等开始、
  35 项开关目录、选中/未选/子项依赖/空选择全关并拒绝/旧 id/配置不可写/保留注释。
- 真机：电脑端桌面程序 + 手机新 APK（0.1.4）经 Tailscale Funnel 连接；
  手机界面点开始与停止，核对三月七运行记录 task=main、服务端 runs 记录结束来源、开关写回与进程清理。
