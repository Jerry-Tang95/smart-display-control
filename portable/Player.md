# Smart Display · Windows x64 播放端

请在连接电视的电脑上完整解压到可写目录。要求 Windows 10/11 x64 和本机 Microsoft Edge。包内已包含 Python 3.12.10 与运行依赖，运行时无需安装 Python 或下载依赖。

1. **仅本机播放**　双击 Start.cmd。它启动服务并用 Edge 全屏播放。首次启动会带入演示场景。
2. **手机或其他电脑控制**　先请 IT 确认内网访问范围与 8765 端口。已有服务先双击 Stop.cmd，再双击 Start-LAN.cmd，按提示输入这台播放电脑的获准内网 IPv4 地址。主控端填入 data/LAN.txt 中的地址。请勿开放公网访问。
3. **首次设置**　先在播放电脑上双击 Open-Admin.cmd，在浏览器中创建首个管理员。一次性初始化码在 data/setup.txt，创建后自动删除。管理员可为其他人员创建独立播控员账号。主控端用现有账号登录。
4. **退出**　双击 Stop.cmd，关闭本包启动的播放窗口并停止服务。若窗口未关闭，可在播放窗口按 Alt+F4。仅退出浏览器不会停止服务。
5. **维护**　保留 data 目录，其中包含实际数据库、素材、凭据和日志。请勿共享配对码或把整套已使用的目录公开上传。建议先在系统设置备份，再升级或迁移。

默认端口为 8765。如本机已有其他实例，请确认实例归属，先停止旧服务，避免端口冲突。启动异常时查看 data/startup.log 和 data/server.log。电视播放期间请保持展厅电脑开机并避免睡眠。

## 背景音乐

在管理后台打开“背景音乐”上传 MP3、WAV、M4A 或 OGG。用“素材管理 → 插播”给单条视频选曲，或在“场景管理 → 编辑”中给轮播设置配乐。播控中心可以临时换曲、开关音乐、设置循环及音量。视频原声可单独静音。若浏览器限制自动播放声音，请在播放电脑上点击一次播放画面。

## 迁移已有项目

新解压目录首次启动使用独立数据。若要继续使用已有真实场景，请先在旧服务中备份，正常停止旧服务，将旧项目完整 data 目录复制到尚未启动的新解压目录中，再启动新包。保留旧副本以便回退。避免直接覆盖另一套已投入使用的数据库。

## 第三方组件

Python 许可证见 runtime/LICENSE.txt，Python 依赖包及许可证保留在 runtime/packages，Lucide 许可见 web/package/LICENSE。PyAV 提供的视频解码组件包含 FFmpeg 库。组件及上游源码见 [Python](https://www.python.org/downloads/release/python-31210/)、[PyAV](https://github.com/PyAV-Org/PyAV/tree/v16.0.1)、[FFmpeg](https://ffmpeg.org/download.html)。本项目文档见 [GitHub](https://github.com/Jerry-Tang95/smart-display-control)。
