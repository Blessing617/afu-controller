# Delta：engine-compatibility

## Purpose

让程序知道自己面对的是哪个版本的 MAA / BetterGI / 三月七，并按该版本选择启动参数、
完成判据与数据目录；工具升级导致接口或目录变化时，表现为一句能照着做的提示，
而不是一次莫名其妙的失败。

## ADDED Requirements

### Requirement: 识别工具实际版本

系统 SHALL 识别三个自动化工具**实际运行**的版本号，SHALL NOT 依赖安装目录名。
版本来源优先级：可执行文件版本信息 → 工具自身查询命令（三月七用 --status --json 的 version）→
「未知版本」。识别结果 SHALL 出现在任务日志中；识别失败 SHALL NOT 阻塞启动。

#### Scenario: 目录名与实际版本不一致

- GIVEN MAA 安装目录名写着 v5.17.2，实际程序已是 6.23.2
- WHEN 系统识别版本
- THEN 以可执行文件版本信息为准，显示 6.23.2
- AND 日志里不出现目录名里的旧版本

#### Scenario: 可执行文件没有版本资源

- GIVEN 三月七的 m7a.exe 没有版本资源（实测 FileVersion 为空）
- WHEN 系统识别版本
- THEN 调用 --status --json 取其 version
- AND 得到 v2026.11.30 这类值并记入日志

### Requirement: 按版本选择调用方式与数据目录

启动参数、完成判据、日志路径与运行记录目录 SHALL 由「版本 → 调用方式」的矩阵决定，
SHALL NOT 在调用方代码里写死。
三月七的运行记录目录 SHALL 从 --status --json 的 data_dir 推导，并 SHALL 兼容旧的
安装目录旁 logs/runs 布局。

#### Scenario: 三月七数据目录迁移

- GIVEN 已安装的三月七使用 userdata 布局（data_dir 指向安装目录下 userdata）
- WHEN 启动一次任务
- THEN 从 data_dir/logs/runs 读取运行记录
- AND 不再从安装目录旁 logs/runs 读取
- AND 能找到本次运行的 run_id 记录并据此判定终态

#### Scenario: 旧版三月七仍是旧布局

- GIVEN 三月七版本较旧、运行记录在安装目录旁 logs/runs
- WHEN 启动任务
- THEN 两个位置都查一遍，取本次新出现的那条记录

#### Scenario: 已覆盖版本

- GIVEN 工具版本落在矩阵区间内
- WHEN 启动任务
- THEN 使用该区间的启动参数与完成判据
- AND 日志标注命中哪一档

#### Scenario: 高于已验证范围的新版本

- GIVEN 工具版本高于矩阵所有区间上限
- WHEN 启动任务
- THEN 使用最接近的一档继续执行
- AND 日志与界面标注「未验证版本 X，可能失败」

#### Scenario: 低于最低支持版本

- GIVEN 工具版本低于矩阵声明的最低支持版本
- WHEN 用户点击开始
- THEN 拒绝启动
- AND 提示「当前版本 X 过旧，请升级到 Y 或更高」

### Requirement: 接口变化时的可读失败

当工具升级导致完成判据不再匹配时，失败信息 SHALL 说明「未检测到完成标志」并给出该工具的
版本号，SHALL NOT 只返回退出码或「退出但未检测到完成标志」这类无版本信息的描述。

#### Scenario: 完成标志消失

- GIVEN 新版本工具调整了日志文案
- WHEN 任务在工具退出后仍没有匹配到完成标志
- THEN 任务失败并说明「版本 X 的日志里没有找到完成标志」
- AND 提示可能是工具更新导致，建议查看最新适配说明
