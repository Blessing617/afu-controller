# 验证记录（2027-01-01）

## 自动化

- 服务端测试：`server/.venv/Scripts/python.exe -m pytest tests -q` → **201 passed**
  （顺手把 `test_version_compat.py` 里写死 BetterGI 0.67 的断言改成只校验能读到版本号，本机实际已是 0.69.0）。
- 分层检查 `check_layers.py` 通过；`scripts/check_file_size.py` 无新增超限文件；`check_design_tokens.py` 通过。
- Android：用仓库自带的 `.gradle-dl/gradle-8.9` 离线执行 `:app:compileDebugKotlin` → exit 0。

## 真机（Windows 实机 + 已授权 ADB 的安卓手机）

环境：三月七 `v2026.12.26`（`F:\星穹铁道\March7thAssistant_full`），手机 `cfcb7b42` 已授权；
用**新代码**以管理员权限起服务（复用已配对的数据目录），通过 API 触发星铁任务。

1. **写回失败不启动（非管理员）**：普通权限下 `config.yaml` 所在目录不可写 →
   任务 `814ddfa9ca8c` 以 `failed / exception` 结束，日志写明「没有权限读写三月七配置…」，
   三月七 `active_run` 仍为空、没有启动完整运行。记录在
   `dist/阿福代肝控制器/data/runs/814ddfa9ca8c.json`。
2. **真实完整运行（管理员）**：POST `/api/tasks/starrail/run`，tasks=`["daily_enable","power_enable"]` →
   - 运行 `3b9ce445aa43`，标题「星铁·完整运行」；
   - 写回只改了两个布尔行（`activity_enable`、`reward_enable` 由 true→false，`daily_enable`/`power_enable` 原本就是 true），其余行与注释不变，生成 `config.yaml.bak-orch`；
   - 直接执行 `m7a.exe main --after-finish None --detach --json`，拿到引擎运行编号 `20270101-233422-4c5e`；
   - 三月七运行记录：`task=main, invoker=cli, status=stopped, exit_code=6`（由我们停止）。
3. **断连不解耦验证**：任务运行中 `adb shell am force-stop com.afu.controller` 强制停掉手机 App，
   25 秒后服务端任务仍是「运行中」，`engine_run_id` 不变。
4. **主动停止**：随后 POST `/api/tasks/stop`（按用户要求不要让电脑长时间跑）→
   `state=stopped, end_source=user_stop, end_reason=用户停止`，用时 57.6 秒；
   落盘到 `server/data/runs/3b9ce445aa43.json`；`StarRail.exe`/`m7a.exe` 进程随后已被自动清理。
5. **环境恢复**：用备份还原三月七原来的 `config.yaml`（`activity_enable`、`reward_enable` 回到 true），
   删除备份；停掉测试服务；恢复被临时合并过手机令牌的 `server/data/auth.json`。

## 没有验证到的

- 手机 App 重连后的界面显示：电脑侧访问 Funnel 域名 `/api/health` 返回 000（公网隧道当前不通），
  手机只能重连失败；且手机里安装的 APK 是 0.1.0 旧构建，不含本次新增的「最近一次结果/结束原因」界面。
  需要重建并安装 APK、Funnel 可用后再验。
- 原始症状「跑一段时间自己结束、进程全关」在本次真机 57.6 秒的运行中没有复现；
  本次已落盘结束来源、并修掉「读不到进展来源被当成无进展」的误杀路径，但原始元凶仍未确认（任务 1.4/2.3 保持未勾选）。
