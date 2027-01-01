# 验证记录（2027-01-01，最终版）

## 自动化

- 服务端：`server/.venv/Scripts/python.exe -m pytest tests -q` → **205 passed**。
- 分层检查、文件长度检查（无新增超限）、设计 token 检查通过。
- Android：用仓库自带 `.gradle-dl/gradle-8.9` 离线 `assembleRelease` 成功，产物覆盖 `dist/afu-controller-android.apk`。

## 三月七完整运行：按开源代码重做（第二轮）

读了开源仓库 `moesnow/March7thAssistant` 的 `module/overview/plan.py`、`module/task_catalog.py`、
`module/settings_registry.py`、`module/overview/cards.py`：

- 完整运行由 `plan.STEPS` 的步骤与 `entry_state` 的准入开关决定；「完整运行将执行」界面就是 `cards.preview`。
- 任务页的开关有 35 个布尔项（清体力及准备 5、每日实训 3、活动 5、日常领奖 9、玩法 7、资产管理 6），
  本机 `userdata/config.yaml` 里这 35 个键全部存在且是布尔。
- 第一版只做了 10 个总开关、空选择不改配置（会按三月七旧配置全跑）——已改正为 35 项逐项开关，
  选中 true、其余全部 false；空选择全关并拒绝启动；子项自动带依赖总开关。

## 真机验收（Windows 实机 + 手机 ADB 已授权）

- 电脑端：用新代码启动桌面程序（管理员，源码方式）；手机装新 APK（0.1.4，`adb install -r` 成功，`versionName=0.1.4`），
  经 Tailscale Funnel 显示「已连接」，画面卡能看到电脑桌面上的控制器窗口。
- **选子任务界面（三个游戏共用）**：顶部已选计数 + 全选/清空 + 搜索框；按组显示（星铁 6 组）、
  每组全选/取消与收起；明方舟/原神保留已选区长按拖动排序，星铁不显示拖拽并说明顺序由三月七决定。
  手机截图确认星铁页显示「已选 0/35 项」「清体力及准备 0/5 全选本组 收起」及依赖说明。
- **只勾「清体力」**：手机勾选 → 保存 → 开始 → 服务端 `tasks=['power_enable']`、
  三月七运行编号 `20270101-235836-52f0` 正在运行；配置 35 项里**只有 `power_enable=true`**，
  表外键零改动，生成 `config.yaml.bak-orch`；随后主动停止：`stopped / user_stop`，用时 23 秒，进程已清理。
- **空选择**：单元测试覆盖「35 项全部写 false → 拒绝启动 → 不创建任务记录、不启动 m7a」。
- **旧链路**：`routine` 等旧 CLI id 被忽略，若因此为空按空选择拒绝（单测覆盖）。
- **结束原因展示**：手机星铁页在任务结束后显示最近一次结果卡「星铁·完整运行 / 已停止 / 用时 57 秒 /
  结束原因：你在手机上停止 · 用户停止」。
- **断连**：任务运行中 `adb shell am force-stop com.afu.controller`，25 秒后服务端仍为运行中、`engine_run_id` 不变。
- 另验证过写回失败场景：非管理员时写 `config.yaml` 失败 → 任务 failed、未启动 m7a、日志说明原因。

## 环境状态

- 三月七 `config.yaml` 已还原到测试前内容（power/daily/activity/reward 开），备份文件已删。
- 测试产生的管理员桌面程序仍在运行（端口 8765，新代码），手机 App 已安装 0.1.4 并已连接；
  `server/data/auth.json` 为让手机连上，临时多了手机的那枚 token（原 1 枚 → 现在 2 枚，未还原，保持连接需要）。
- 运行记录保留：`server/data/runs/3b9ce445aa43.json`（第一轮）、`dist/阿福代肝控制器/data/runs/814ddfa9ca8c.json`（写回失败）。
- 临时脚本/截图/下载源码已清理。

## 仍未确认

- 原始症状「跑一段时间自己结束、进程全关」没有被复现（几次真机运行都由我们主动停止），元凶未确认（任务 1.4/2.3 未勾）。
- 发布用的桌面 exe / zip 没有重新打包（当前运行的是源码方式启动的新代码）。
