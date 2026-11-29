# Delta：open-source-release

## ADDED Requirements

### Requirement: 发布产物完整性

每个公开 Release MUST 同时包含桌面端压缩包与手机端 APK，二者 SHALL 由同一次提交构建。
版本号 SHALL 在服务端、安卓构建、git tag、Release 标题四处保持一致，
不一致时构建校验脚本 SHALL 报错失败。
Release 说明 SHALL 列出本次修复的主要问题。

#### Scenario: 发布新版本

- GIVEN 版本号已统一并打上 tag
- WHEN 创建 Release
- THEN 附件同时包含桌面 zip 与 APK
- AND 两者的版本号与 tag 一致

#### Scenario: 版本号不一致

- GIVEN 服务端版本与 gradle 版本号不同
- WHEN 执行发布校验脚本
- THEN 脚本报错并指出哪两处不一致
- AND 不产生 Release

#### Scenario: 手机覆盖安装

- GIVEN 手机上已安装上一版 APK
- WHEN 安装新版本 APK
- THEN 可直接覆盖安装，不需要先卸载
- AND 已保存的地址与配对凭据不被清除
