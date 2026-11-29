# 任务

## 1. 方舟启动链路

- [x] 1.1 抽出 MuMu 就绪判定：新增等待 is_android_started 且 adb 端口可连的函数，上限 120 秒可配置 — 验证：tests/test_mumu_ready.py 覆盖超时与第三次轮询就绪
- [x] 1.2 改写 ensure_online：先等模拟器就绪再启动 MAA；启动后监控进程存活，未上线即退出判定失败 — 验证：tests/test_maa_startup.py 覆盖「立刻退出」「正常上线」「未就绪不启动 MAA」
- [x] 1.3 加「最多两次尝试」外层：第一次失败只清理 MAA 残留再重试，日志写明「第 N 次尝试」 — 验证：单测断言两次尝试与重试成功
- [x] 1.4 自动重试期间不触发自动清理；只有最终终态才清理并保留日志 — 验证：清理仍在 _execute 的 finally，重试在任务内部完成，单测验证 retry 不经过终态
- [x] 1.5 失败原因写进任务 error 与手机端展示（模拟器未就绪 / MAA 启动即退出 / MAA 未上线 / MuMu 启动失败原因） — 验证：真实机器上验证到「启动模拟器失败：mainnx connect failed（errcode -503）」直接写进任务日志
- [ ] 1.6 真机验证完整启动成功路径（模拟器就绪 → MAA 上线 → LinkStart） — 受阻：本会话没有管理员权限，MuMu 无法启动（errcode -503），需要以管理员运行一次发布版确认

## 2. 连接稳定性

- [x] 2.1 客户端断开判定去抖：连续失败 ≥2 且距上次成功 >10s 才断开 — 验证：Gradle 编译通过 + 逻辑走查（项目没有 JVM 单元测试基建，未新增测试依赖）
- [x] 2.2 桌面端口策略：先判断占用者是否本应用，是则复用不漂移；确认是别的程序才换端口并显著提示 — 验证：desktop/main.py 编译通过；连续启动逻辑走查
- [x] 2.3 config.resolve_port 增加 remember 开关，默认不写回；桌面端显式写回、独立跑服务时显式要求写回 — 验证：server/tests/test_port.py 全绿
- [x] 2.4 WebSocket 断线自动重连（5/10/30 秒退避），重连成功拉全量；断开连接时取消 — 验证：编译通过 + 代码走查
- [x] 2.5 端口变更提示加在连接卡最上方，文案与 Funnel 不一致检查统一 — 验证：desktop/ui/overview_connect.py 编译通过

## 3. 三工具版本适配（本机实测版本）

已知：MAA 6.23.2 / BetterGI 0.67.0 / 三月七 v2026.11.30 / MuMuManager 无版本资源。

- [x] 3.1 新增版本探测模块：文件版本信息优先；m7a 走 --status --json 的 version；缓存 10 分钟 — 验证：本机实跑输出 6.23.2 / 0.67.0 / v2026.11.30
- [x] 3.2 建立版本矩阵（参数 / 完成判据 / 数据目录），调用方从矩阵取 — 验证：tests/test_version_compat.py 全绿
- [x] 3.3 修三月七运行记录路径：按 --status 的 data_dir 推导 logs/runs，兼容旧的 exe 旁布局 — 验证：本机实测解析到 userdata/logs/runs，81 条历史记录；tests/test_m7a_runs_dir.py 全绿
- [x] 3.4 MAA 6.23.2 回归：版本与 Configurations→TaskQueue 结构读取正常；线上验证 MAA 会轮询本服务（25 秒 15 次） — 验证：见真机记录；写回开关未在真机上执行（会改动用户队列）
- [x] 3.5 BetterGI 0.67.0 回归：日志路径与完成标志仍匹配；无 ExternalAccessConfig 时按日志判断；兼容滚动无日期文件名 — 验证：短时启动实跑产生日志并被解析；tests/test_bgi_logs.py 全绿
- [x] 3.6 低于最低支持版本拒绝启动；高于已验证范围继续但标注「未验证版本」 — 验证：单测断言两种文案
- [x] 3.7 版本号与兼容结论出现在任务日志与 /api/games 的 versions 字段 — 验证：/api/games 实测返回三个版本

## 4. 发布 v0.1.4

- [x] 4.1 版本号统一为 0.1.4（服务端两处 + gradle 两处 + 桌面侧栏） — 验证：scripts/release_check.py 通过
- [x] 4.2 新增发布校验脚本、打包脚本、上传脚本 — 验证：本地跑通
- [x] 4.3 构建桌面 zip 与 APK；APK 为 release 构建，versionCode=2 / versionName=0.1.4 — 验证：aapt2 dump badging
- [x] 4.4 建 v0.1.4 tag 与 Release，zip 与 APK 两个附件都上传 — 验证：GitHub API 查到两个附件（13.5MB / 49.5MB）
- [x] 4.5 更新 README 的常见问题与版本适配基线 — 验证：已提交

## 5. 验证与收尾

- [x] 5.1 服务端全量测试通过 — 验证：pytest 172 passed
- [x] 5.2 安卓 assembleRelease 通过 — 验证：BUILD SUCCESSFUL，产出 APK
- [x] 5.3 .spec 校验无 error — 验证：validate.py 退出码 0
- [x] 5.4 清理本次临时产物（临时脚本、工具进程、开发服务） — 验证：_tmp 只剩空目录，8765 端口已释放，无 MAA/MuMu/BetterGI/m7a 进程
