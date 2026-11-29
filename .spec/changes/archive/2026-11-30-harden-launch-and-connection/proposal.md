# 变更：修复首次启动靠重试、连接闪断，并适配三工具新版

## 动机

用户长期使用本程序，最近集中出现三类问题。前两类在代码里有明确落点，
第三类已在本机核对过实际安装的版本，问题同样确认。

### 1. 方舟第一次启动必失败，MAA 和 MuMu 过一会自己关掉，再点一次才好

- 现有启动序列（server/app/engine/maa.py 的 ensure_online）用固定 20 秒等模拟器、
  固定 4 秒等 MAA 窗口，然后最多等 90 秒上线。MuMu 冷启动明显超过 20 秒，
  MAA 在 adb 还没监听时就被拉起，连不上模拟器。
- 失败进入终态后，server/app/core/tasks.py 的 _execute finally 无条件调用
  maybe_auto_cleanup，cleanup.py 把 MAA 与 MuMu 一起关掉——这就是用户看到的
  「自己关了」。全程没有自动重试，只能手动点第二次。

### 2. 手机一会儿「已断开」一会儿又自己连回来

- android 的 AppViewModel.refreshAll 只要一次请求失败就 markDisconnected，
  一次超时就把界面切成断开，5 秒后自动重连又切回。
- server/core/config.py 的 resolve_port 与 desktop/main.py：首选端口 8765 被占用时
  静默漂到 8766 并写回配置，自己上一个实例没退干净也会触发；重启后视情况又漂回来，
  手机里保存的地址与 Funnel 指向的 8765 就时而有效时而无效。

### 3. 三个工具都更新了，需要适配

本机实测（2026-11-29）已安装并可读出版本：

| 工具 | 路径 | 实际版本 | 代码按哪个版本写的 | 结论 |
|---|---|---|---|---|
| MAA | F:\MuMu模拟器\明日方舟脚本\MAA-v5.17.2-win-x64 | 6.23.2 | 6.21.4（docs/02） | 配置结构仍是 Configurations→TaskQueue，写回逻辑可用；需回归验证 |
| BetterGI | F:\原神\工具\BetterGI | 0.67.0 | 0.66.0（bgi_probe 注释） | 日志路径 log/better-genshin-impactYYYYMMDD.log 未变，完成标志「一条龙和配置组任务结束」仍在；ExternalAccessConfig 仍未启用，探测按预期返回 None |
| 三月七 | F:\星穹铁道\March7thAssistant_full | v2026.11.30 | 未记录版本 | **运行记录从 logs/runs 迁到 userdata/logs/runs**（data_layout=userdata），现有 m7a_session 写死 exe 旁边 logs/runs，会永远读不到记录，任务只能跑满卡死判定后失败 |
| MuMu | F:\MuMu模拟器\nx_main\MuMuManager.exe | 无版本资源 | — | 就绪判定改用它自己的 info 输出 |

m7a 的 CLI 本身向后兼容（--status --json / --after-finish / --detach / --control 都在），
真正断的是数据目录布局。这类「下次更新又会变」的东西，需要一个版本矩阵而不是继续写死。

最后按用户要求发布 v0.1.4，桌面 zip 与手机 APK 都上传到 GitHub Release。
上一个 release（v0.1.3）只传了桌面 zip，缺 APK。

## 范围

在范围内：

- 方舟启动链路：等模拟器真正就绪、监控 MAA 是否启动即退出、失败自动重试一次、
  重试期间不做自动清理、失败原因写到手机上。
- 连接稳定性：断开判定去抖、端口不因自身残留而漂移、WebSocket 断开后自动重连。
- 三个工具的版本识别与按版本取调用方式；**修好三月七运行记录的新路径**；
  MAA 6.23.2 / BetterGI 0.67.0 回归验证。
- 发布 v0.1.4：版本号统一、构建桌面 zip 与 APK、上传 GitHub Release。
- 顺带修正 resource-cleanup 规格里「用户停止不清理」的旧描述——用户已确认
  现在的行为就是「停止也全关」，规格要跟代码一致。

不在范围内：

- MAA / BetterGI / 三月七 自身的 bug 与行为差异（只在我们这一侧适配或给出提示）。
- 界面重做、视觉调整、新增游戏或新增自动化能力。
- 代码混淆、上架商店、正式 keystore 签名（继续用 debug 签名，保证可覆盖安装）。
- 更换 Funnel 方案或引入 cloudflared。

## 方法

方舟：把「等固定秒数」换成「等真实就绪信号」——MuMuManager info 里
is_android_started 为真且 adb 端口可连，才启动 MAA；启动后跟踪进程存活，
MAA 在从未上线的情况下退出即判该次尝试失败。整个启动序列包装成「最多两次尝试」，
第二次前只清理 MAA 残留（保留已就绪的模拟器）。

连接：一次失败不再改状态，连续两次失败且距上次成功超过 10 秒才断开；
桌面端先判断端口占用者是不是自己的实例，是则复用、不写回端口；
WS 断开按 5/10/30 秒退避重连，成功后拉一次全量。

版本：新增引擎版本探测（文件版本信息优先，m7a 用 --status --json 的 version 与
data_dir），建立「版本 → 启动参数 + 完成判据 + 数据目录」矩阵；
m7a 的运行记录目录从 status 的 data_dir 推导，不再写死。

发布：版本号只在服务端常量与安卓 gradle 两处声明，脚本校验 tag 与标题一致；
构建脚本一次产出 zip + APK 并上传。
