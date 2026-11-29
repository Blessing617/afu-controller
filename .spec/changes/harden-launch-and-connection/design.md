# 设计：怎么做，以及为什么这么选

## 1. 方舟启动：等就绪信号，不等秒数

**现状问题**：ensure_online 里 20 秒是拍脑袋值。MuMu 冷启动在这台机器上明显更久
（12.8GB 提交内存的实例），MAA 起来时 adb 还没监听，连不上模拟器。

**方案**：

- 新增 platform/mumu.py（把 cleanup.py 里已有的 MuMuManager 调用抽成一层）：
  - launch(instance) 启动实例；
  - wait_ready(timeout)：轮询 MuMuManager info -v all，直到实例
    is_android_started 为真；同时 connect 127.0.0.1:16384（端口从 MAA 配置的
    Address 读，读不到用默认），两者都成立才算就绪；
  - 轮询 1 秒，默认上限 120 秒，可配置；超时返回明确原因。
- 就绪后才 _spawn(MAA.exe)。MAA 启动后：
  - 记录启动时刻；每 2 秒检查进程是否还在（复用 _enum_processes）；
  - 若进程在 MAA.online() 为真之前消失，本次尝试判失败，原因
    「MAA 启动后退出（未上线）」。
- 把「起模拟器 → 等就绪 → 起 MAA → 等上线」封装成 ensure_online_once；
  外层 ensure_online 负责最多两次尝试：
  - 第 1 次失败 → 日志写原因 → 只关残留 MAA（保留模拟器，避免再来一轮冷启动）
    → 等 3 秒 → 第 2 次；
  - 第 2 次失败 → 返回失败，错误信息包含两次尝试各自的原因。
- 自动重试期间不触发 maybe_auto_cleanup：_execute 的 finally 清理改成
  「只有任务进入最终终态才清理」。

**为什么保留上限**：无限等会让「模拟器坏了」变成永远挂着的任务。
120 秒在冷启动之上留了余量，超时信息写明卡在哪一步。

## 2. 连接：去抖 + 端口稳定 + 推送恢复

**去抖**：AppViewModel 加 failStreak 与 lastOkAt。
- 请求失败（非 401）时 failStreak += 1；
- failStreak >= 2 且 now - lastOkAt > 10s 才 markDisconnected；
- 任何成功都清空 failStreak 并更新 lastOkAt。
- 5 秒自动重试与 15 秒检出上限不变。

**端口稳定**：
- desktop/main.py 启动顺序改为：先 _port_open(8765)；开着就请求 /api/health，
  判断是不是本应用：
  - 是 → 复用（external=True），不改端口、不写配置；
  - 不是 → 才 resolve_port() 换端口，并在界面顶部醒目提示
    「8765 被其他程序占用，已改用 876X，手机上的地址需要更新」。
- config.resolve_port 增加 persist 参数（默认 False），写回由桌面端显式决定。

**推送恢复**：openWs 的 onFailure/onClosed 调度重连，退避 5s → 10s → 30s（封顶），
重连成功 refreshAll()；用户点「断开连接」时取消。

## 3. 版本适配（矩阵 + 数据目录推导）

**探测**：engine/version.py
- 优先读 Windows 文件版本信息（GetFileVersionInfoW），实测 MAA 6.23.2、
  BetterGI 0.67.0 都能读到；
- m7a 与 MuMuManager 没有文件版本资源，改读 m7a.exe --status --json 的
  version（v2026.11.30）与 data_dir；
- 结果缓存 10 分钟。

**矩阵**：engine/compat.py，形如

    MATRIX = {
      "maa":       [{"min": "6.21", "max": None, "launch": [], "config": "gui.new.json"}],
      "bettergi":  [{"min": "0.66", "max": None, "args": ["--startOneDragon"],
                     "log": "log/better-genshin-impact{date}.log",
                     "done": "一条龙和配置组任务结束"}],
      "m7a":       [{"min": "v2026.10", "max": None,
                     "args": ["daily", "--after-finish", "None", "--detach", "--json"],
                     "data_layout": "status"}],
    }

data_layout 取 status 的含义：运行记录目录不再写死，取 --status --json 的 data_dir
再加 logs/runs。旧布局（exe 旁边 logs/runs）作为回退，两个位置都找一遍并取新记录。
这是本次修三月七的核心一行。

**边界**：矩阵只描述「调用方式与判据」，不描述引擎内部行为；工具大版本更新后
只改矩阵一行。

## 4. 发布 v0.1.4

- 版本号来源：server/app/main.py 与 api/health.py 的 VERSION、android
  build.gradle.kts 的 versionCode/versionName。
- scripts/release_check.py 校验三处一致与 tag 一致；
  scripts/package_release.ps1 产出 dist zip 与 assembleRelease。
- 上传用 GitHub REST API（本机没有 gh CLI）：POST /releases 建 tag，
  再传两个附件。token 不进仓库。

## 风险

- 本机三工具都已安装，可以跑真实启动链路验证；但跑方舟会真的启动模拟器与游戏，
  需要用户在场或至少确认可以占用这台机器（任务里安排成一次受控的真机验证）。
- 端口策略改动会影响手机里已保存的地址：若当前保存的是 8766，改回 8765 后
  需要重新填写。发布说明要写清楚。
