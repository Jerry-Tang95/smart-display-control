# 更新日志

## v2.0.0 · 互动展厅与播控系统

2026-12-26　[Windows x64 免安装包](https://github.com/Jerry-Tang95/smart-display-control/releases/download/v2.0.0/SmartDisplay-Player-Windows-x64.zip) · [GitHub Release](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v2.0.0) · [对比 v1.1.0](https://github.com/Jerry-Tang95/smart-display-control/compare/v1.1.0...v2.0.0)

### 顾客端

- 轮播时轻触进入**案例展示、项目介绍、医生团队、走进广大**。结束体验或超时后清空本轮收藏与面诊清单，返回轮播。
- 拖动首页光圈选择面部位置，从正面、侧面图谱找项目。案例支持并排对照、拖动分界线、双指缩放。三维展台可旋转头模，分别查看外观和骨骼参考。
- 颌面外科细分为正颌、颌面、颏成型，保留整形外科、无创科和皮肤科。首页推荐、关联浏览与手机筛选沿用所选子分类。
- 可选微笑互动镜、掌心花园和隔空导览。正式播放默认关闭镜头，管理员启用后仍需顾客每次主动确认。应用在本机处理视频帧，不申请麦克风、不保存或上传视频。

### 工作人员端

- 手机可以按栏目、科室和子分类查找资料，直接在大屏打开指定医生、案例或项目。手机导览与人工接管分开，手机无法远程开启摄像头。
- 管理员可保存草稿、预览、发布、设置跨栏目关联，并逐栏停用示例。发布时检查版本和素材，草稿不影响正在展示的内容。
- “恢复自动”旁新增“随机播放”。当前素材继续播放，下一项开始随机，循环时每轮重新打乱。插播前确认时长，默认 15 分钟。
- 支持文件夹批量上传、按组添加场景、背景音乐和定时播放。播放端回报实际画面、互动栏目和故障状态。

### 修复与验证

修复了计划被旧页面覆盖、旧封面切错场景、跨午夜冲突漏报、单次场景停帧、视频失败无限重试、保底时镜头未关闭、刷新重开旧资料及重复启动清除局域网提示等问题。[13 项修复与对应回归测试](ACCEPTANCE.md#13-项问题回归)

播放代码完成 26 个脚本的回归，30 分钟轮播记录 385 次画面呈现、0 次故障。公开 ZIP 通过独立 Edge 全屏测试和 v1.1.0 示例库迁移验证。实体触屏、真实相机、现场局域网及音响需在安装现场核对。

### 下载与升级

下载 `SmartDisplay-Player-Windows-x64.zip`（80,141,127 字节），在 PowerShell 中用 `Get-FileHash .\SmartDisplay-Player-Windows-x64.zip -Algorithm SHA256` 核对。

```text
913bca73370d69470e4723d0d25ce6e020ccf403fa860f7e2e4f721e94b434e4
```

首次使用请完整解压并双击 `Start.cmd`。升级须先备份、停止旧服务，将完整 `data` 复制到尚未启动的新目录，再按原网络模式启动。旧库由管理员核对内容后主动启用互动展厅。[完整升级步骤](README.md#从旧版升级)

公开包使用文字院名，未附带专用院标或运行数据。内置人物与案例是虚构示例，不代表医院真实医生、病例或疗效。

## 历史版本

| 版本 | 发布内容 |
| --- | --- |
| [v1.1.0](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v1.1.0) | 背景音乐与视频轮播 |
| [v1.0.1](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v1.0.1) | 播放队列点按预览 |
| [v1.0.0](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v1.0.0) | Windows x64 免安装播放端与本地服务 |
