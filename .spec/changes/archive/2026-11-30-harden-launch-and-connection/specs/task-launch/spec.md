# Delta：task-launch

## ADDED Requirements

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
