# Delta：resource-cleanup

## MODIFIED Requirements

### Requirement: 任务结束后自动清理

系统 SHALL 在任务进入终态（成功、失败、超时、用户主动停止）后，自动关闭该任务拉起的游戏与工具进程，释放内存。
用户主动停止 SHALL 与其它终态一样触发清理：用户要的是「全停」，不希望还有游戏在后台占着几个 G。
启动失败后的自动重试进行中 SHALL NOT 触发清理；只有任务进入最终终态后才清理。
方舟任务 SHALL 关闭 MuMu 的**主程序**（不只是虚拟机进程）。

#### Scenario: 任务成功结束

- GIVEN 某个游戏任务成功完成
- WHEN 任务进入 success 状态
- THEN 关闭该游戏对应的游戏进程与自动化工具
- AND 方舟任务关闭 MuMu 主程序与虚拟机

#### Scenario: 任务失败或超时

- GIVEN 任务以 failed 或 timeout 结束
- WHEN 任务进入终态
- THEN 同样执行清理，避免残留进程继续占用内存

#### Scenario: 用户主动停止

- GIVEN 任务被用户停止（stopped）
- WHEN 任务进入终态
- THEN 按同一规则清理该游戏相关进程
- AND 已保存的配置与配对凭据不受影响

#### Scenario: 自动重试进行中不清理

- GIVEN 方舟任务第一次启动尝试失败并进入自动重试
- WHEN 自动重试还没结束
- THEN MAA 与模拟器不被关闭
- AND 用户不会看到窗口「自己关了」

#### Scenario: 清理可以关闭

- GIVEN 用户希望任务结束后保留游戏
- WHEN 配置里把自动清理关掉
- THEN 任务结束不再动这些进程
