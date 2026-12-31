# 更新日志

## v2.8.1 · 医生团队照片加载提速

2026-12-31　[Windows x64 免安装包](https://github.com/Jerry-Tang95/smart-display-control/releases/download/v2.8.1/SmartDisplay-Player-Windows-x64.zip) · [GitHub Release](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v2.8.1) · [对比 v2.8.0](https://github.com/Jerry-Tang95/smart-display-control/compare/v2.8.0...v2.8.1)

打开「医生团队」时，普通屏幕优先显示卡片预览，4K 屏幕和单人介绍使用更清晰的预览。原有照片、透明背景、取景位置和缩放比例保留。需要看细节时，在「医生介绍」或「简介图集」里放大即可读取原图。

- **减少等待**　点开卡片时先保留同一位医生已显示的照片，等详情图解码完再替换。连续切换、退出或接管时，迟到的图片不会盖住新页面。
- **已有档案自动提速**　首次启动后在后台分批准备预览，无需重新上传或重新发布。预览尚未就绪时仍可读取原图。恢复备份后自动补图，删除未引用的素材时一并清理预览。
- **横竖屏布局**　四个特色项目在宽屏并排展示，在竖屏分成两行。优化了窄屏下科室和医生方向的排版。

本版沿用数据库版本 6。更新后按 `Ctrl+F5` 刷新电脑端，手机重新打开播控中心。草稿和已发布内容继续分开管理，公开包只含虚构示例。[医生照片说明](README.md#医生形象照的显示与原图) · [升级步骤](README.md#从旧版升级) · [验收记录](ACCEPTANCE.md#v281-公开版)

公开版 `SmartDisplay-Player-Windows-x64.zip` 共 104,527,136 字节。使用 PowerShell 运行 `Get-FileHash .\SmartDisplay-Player-Windows-x64.zip -Algorithm SHA256` 核对。

```text
17f73d3f25a26e6305e397603e098a9d94fcfab4b2a8cee827d0bad8487197fa
```

## v2.8.0 · 红包活动管理与奖品图库

2026-12-31　[Windows x64 免安装包](https://github.com/Jerry-Tang95/smart-display-control/releases/download/v2.8.0/SmartDisplay-Player-Windows-x64.zip) · [GitHub Release](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v2.8.0) · [对比 v2.7.0](https://github.com/Jerry-Tang95/smart-display-control/compare/v2.7.0...v2.8.0)

「红包抽奖」支持发布后修改、删除与还原。升级后电脑按 `Ctrl+F5` 刷新，手机重新打开管理页。已有活动、总开关、活动卡及历史记录会保留。

- **修改活动**　打开已发布或已暂停的活动，点「修改活动」。可以调整开始时间、参与方式、中奖率、各档奖品、库存、封面及规则。保存前会检查历史用量和未使用卡。已中奖的顾客保留原奖品及领奖条件。
- **删除活动**　确认后停止抽奖，移入「已删除」。工作人员仍可查记录、办理有效期内的核销。管理员可导出或还原至已结束，重新举办可复制为草稿。
- **规则开关**　「活动概览」中的「大屏显示活动规则」默认关闭。可随时打开或收起，切换时保留当前顾客的抽奖资格。关闭时播放页不接收活动规则正文、奖池清单与咨询方式。
- **奖品图库**　点「奖池设置」的奖品缩略图，新增香氛美妆、数码好物、居家生活、岭南文创、节日礼遇 20 张透明底图片，保留原有 4 款和自有素材。中奖页显示所填价值，填 0 隐藏。内置商品均为虚构示意。
- **现场操作**　概览会提示开始时间和入口状态。需要提前开放时，可在修改活动时清空开始时间。抽奖记录区分已过期和待核销，CSV 保留每笔抽奖时的奖名、价值、地点和期限。
- **备份与更新**　备份完成后才会出现在校验列表中。联网和离线更新会等待专用播放窗口退出，避免因窗口关闭稍慢或残留的进程标记而误判。

首次启用新版程序会把旧数据库迁移到版本 6。升级前请完整备份程序及数据。修改奖池会退出未开封的选择，请在两位顾客之间操作。详情见[使用说明](README.md#红包抽奖)与[升级步骤](README.md#从旧版升级)。

公开版 `SmartDisplay-Player-Windows-x64.zip` 共 104,524,222 字节。使用 PowerShell 运行 `Get-FileHash .\SmartDisplay-Player-Windows-x64.zip -Algorithm SHA256` 核对。

```text
963a72642962a3f182f9052d6fe52cb3587ef035ba1ff2de01c80e43b8b14fcd
```

## v2.7.0 · 今日花开与红包抽奖

2026-12-31　[Windows x64 免安装包](https://github.com/Jerry-Tang95/smart-display-control/releases/download/v2.7.0/SmartDisplay-Player-Windows-x64.zip) · [GitHub Release](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v2.7.0) · [对比 v2.6.1](https://github.com/Jerry-Tang95/smart-display-control/compare/v2.6.1...v2.7.0)

本版在「寄语管理」下方新增独立的「红包抽奖」。升级后总开关默认关闭，轮播、寄语和展厅设置保留。

- **直接试拆**　用管理员账号打开「红包抽奖 → 预览演练」，选择一个中奖或未中奖结果。无需发布，不消耗名额，也不生成核销记录。
- **今日花开**　活动开启时，正常轮播上悬浮一封红包。轻触后进入「今日花开」，可选木棉金印、云锦丝带、西关花窗或珠江映月。换封面不计次。支持拖动、跳过动画、横竖屏、减少动态效果和无 WebGL 降级。
- **奖池管理**　总中奖率和分档比例可精确到 0.01%。固定总份数按整份不放回抽取，每次固定概率模式独立抽取，任一奖项耗尽即停止。奖品图片、库存、价值和祝福语可配置，发布时锁定奖池和规则。
- **现场接待**　支持一次性活动卡、工作人员逐次放行和自助参与。新增核销、更正、记录导出和恢复备份后对账。自助模式无法限制每人一次，限次活动建议使用活动卡。
- **播控衔接**　互动期间轮播继续计时并静音。接管、插播、特殊活动、待机、保底及展厅导览优先。未开封返回轮播时会收回资格，原卡可再次放行。

更新前请完整备份播放器和数据。首次启动会把旧数据库迁移至版本 5。电脑按 `Ctrl+F5` 刷新，手机重新打开播控中心。内置礼品和活动数字是虚构示例，正式发布前请核对。详见[使用说明](README.md#红包抽奖)和[升级步骤](README.md#从旧版升级)。

公开版 `SmartDisplay-Player-Windows-x64.zip` 共 97,486,520 字节。使用 PowerShell 运行 `Get-FileHash .\SmartDisplay-Player-Windows-x64.zip -Algorithm SHA256` 核对。

```text
6e6737bde80344e6d11769facb523614896230f33dd53b74aaccd07ee015f812
```

## v2.6.1 · 寄语动效与触控优化

2026-12-30　[Windows x64 免安装包](https://github.com/Jerry-Tang95/smart-display-control/releases/download/v2.6.1/SmartDisplay-Player-Windows-x64.zip) · [GitHub Release](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v2.6.1) · [对比 v2.6.0](https://github.com/Jerry-Tang95/smart-display-control/compare/v2.6.0...v2.6.1)

- 四款信封支持轻按反馈、跟手拖动、松手惯性、弧线飞入和立体翻盖。信纸从前袋后方抽出，保留各款纸纹和封口装饰。系统开启减少动态效果时可直接读写。
- 轻点“寄语”依次换信。支持在手写信笺上横滑、使用左右方向键和快速点击“下一封”。长信只滚动正文区域，底部按钮始终可用。“全部寄语”用已公开的顾客原文开头区分来信。
- 修复输入表情时提前达到字数上限的问题。服务器确认后才播放投递动效。顾客留言默认仅院内查看，主动同意匿名展示并经管理员审核通过后才能上屏。
- 连续审批保留筛选。管理员新增寄语或顾客留言丢失回执后，原样重试不会重复创建。后台更新其他寄语时保留当前读信或拖动操作。

从 v2.6.0 升级保留寄语内容、开关、信封样式和审核状态，数据库版本仍为 4。更早版本首次启动会自动迁移。更新前请备份，更新后按 `Ctrl+F5` 刷新播控中心。总开关及换款仍由管理员在“寄语管理”操作。

公开版 `SmartDisplay-Player-Windows-x64.zip` 共 95,739,085 字节。使用 PowerShell 运行 `Get-FileHash .\SmartDisplay-Player-Windows-x64.zip -Algorithm SHA256` 核对。

```text
9e58d743146b111803853e2fa8e3d602a3f476c69be88aa25b994982cedc1c0b
```

## v2.6.0 · 寄语管理与顾客留言

2026-12-30　[Windows x64 免安装包](https://github.com/Jerry-Tang95/smart-display-control/releases/download/v2.6.0/SmartDisplay-Player-Windows-x64.zip) · [GitHub Release](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v2.6.0) · [对比 v2.5.2](https://github.com/Jerry-Tang95/smart-display-control/compare/v2.5.2...v2.6.0)

- 管理员可在“寄语管理”控制总开关、信封飘落、点击显示及四款信封样式，编辑、预览和发布医院寄语、员工祝福。
- 顾客可拖动随机飘落的小信封，点开手写寄语或提交留言。默认仅供医院查看，顾客同意匿名展示且经管理员审核通过才会上屏。
- 寄语默认开启，内置两封医院寄语和一封员工祝福示例。进入展厅、接管、插播、待机或关闭寄语时会清空未提交的留言。改进进程号文件写入，避免重启时读到空值。
- v2.1.0 至 v2.5.2 可用离线包直接升级。首次启动时数据库升级至版本 4，保留原有配置及资料。回退需从同一份备份恢复旧程序和旧数据。更新后按 `Ctrl+F5` 刷新播控中心。

公开版 `SmartDisplay-Player-Windows-x64.zip` 共 95,729,287 字节。使用 PowerShell 运行 `Get-FileHash .\SmartDisplay-Player-Windows-x64.zip -Algorithm SHA256` 核对。

```text
935cb2b9bbc2c8a497e6b38525485b8749a44056451e628c01b06388da3ec9eb
```

[寄语管理](README.md#寄语管理) · [离线更新](README.md#离线更新包) · [验收记录](ACCEPTANCE.md#v260-公开版) · [更新脚本](https://raw.githubusercontent.com/Jerry-Tang95/smart-display-control/v2.6.0/portable/Update.cmd)

## v2.5.2 · 修复多选素材时预览和按钮被裁切

2026-12-30　[Windows x64 免安装包](https://github.com/Jerry-Tang95/smart-display-control/releases/download/v2.5.2/SmartDisplay-Player-Windows-x64.zip) · [GitHub Release](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v2.5.2) · [对比 v2.5.1](https://github.com/Jerry-Tang95/smart-display-control/compare/v2.5.1...v2.5.2)

- 选择多份素材时，缩略图在底部独立横向滚动。右侧预览、关闭按钮和底部操作区保持在窗口内。切换文件夹或筛选后仍保留已选素材。
- v2.5.1 原版和已应用素材选择窗口补丁的播放器都可直接升级。先保存编辑内容。联网时双击原目录中的 `Update.cmd`，离线时使用 v2.5.2 离线包中的“离线更新.cmd”。更新后按 `Ctrl+F5` 刷新播控中心。
- 沿用数据库版本 3，保留原素材、配置、配对、场景、排期、院标与展厅草稿。补充院内轮播素材来源说明，院内素材单独交付。

公开版 `SmartDisplay-Player-Windows-x64.zip` 共 80,893,546 字节。使用 PowerShell 运行 `Get-FileHash .\SmartDisplay-Player-Windows-x64.zip -Algorithm SHA256` 核对。

```text
b34c92f987a67932c106202b063394fa21784b6f1e75abe1190084a251efe944
```

[升级说明](README.md#一键更新) · [验收记录](ACCEPTANCE.md#v252-公开版) · [更新脚本](https://raw.githubusercontent.com/Jerry-Tang95/smart-display-control/v2.5.2/portable/Update.cmd)

## v2.5.1 · 播控中心显示实际程序版本

2026-12-29　[Windows x64 免安装包](https://github.com/Jerry-Tang95/smart-display-control/releases/download/v2.5.1/SmartDisplay-Player-Windows-x64.zip) · [GitHub Release](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v2.5.1) · [对比 v2.5.0](https://github.com/Jerry-Tang95/smart-display-control/compare/v2.5.0...v2.5.1)

- 修正播控中心一直显示“光影展厅 2.0”的问题。侧栏、登录页和浏览器标签页统一使用本机播放器的版本号。版本说明缺失或格式不符时仅显示“光影展厅”。
- v2.5.0 及已使用版本显示补丁的播放器均可直接升级。先保存编辑内容，双击原目录的 `Update.cmd`，升级后按 `Ctrl+F5` 刷新。手机重新打开管理页。
- 沿用数据库版本 3，保留原素材、账号、配对、场景、计划、院标和展厅草稿。更新程序不会发布草稿。公开包仅含虚构示例。

公开版 `SmartDisplay-Player-Windows-x64.zip` 共 80,892,915 字节。用 PowerShell 运行 `Get-FileHash .\SmartDisplay-Player-Windows-x64.zip -Algorithm SHA256` 核对。

```text
ca9207bfd9c695095ba6f48f58a148d1937f851e16d3b90b2ea8ba36854acbef
```

[升级说明](README.md#一键更新) · [验收记录](ACCEPTANCE.md#v251-公开版) · [更新脚本](https://raw.githubusercontent.com/Jerry-Tang95/smart-display-control/v2.5.1/portable/Update.cmd)

## v2.5.0 · 互动展厅医生档案与院内离线更新

2026-12-29　[Windows x64 免安装包](https://github.com/Jerry-Tang95/smart-display-control/releases/download/v2.5.0/SmartDisplay-Player-Windows-x64.zip) · [GitHub Release](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v2.5.0) · [对比 v2.4.0](https://github.com/Jerry-Tang95/smart-display-control/compare/v2.4.0...v2.5.0)

- 新增医生档案，支持上传和更换照片、调整构图、维护专业资历、特色项目及面诊问题。可单独预览、排序和停用医生。普通资料原有的 100 个位置保留，另增 30 个医生档案位置。
- 展厅中的医生主页与特色项目双向跳转，手机导览与大屏共用同一个发布版本及顺序。仅管理员能预览未发布的内容。
- 院内离线更新包单独携带经院方提供的资料，在已初始化的旧播放器上先完整备份并校验。新增内容进入草稿，不改原有播放场景、计划或已发布展厅，同名医生跳过。导入后校验原数据，失败回退。
- 公开版沿用数据库版本 3，仅提供虚构示例。v2.2.0 至 v2.4.0 可直接双击原播放器内的 `Update.cmd`。如需导入院内资料，请直接使用专用离线包，同版不会重复执行更新。

公开版 `SmartDisplay-Player-Windows-x64.zip` 共 80,892,461 字节。用 PowerShell 运行 `Get-FileHash .\SmartDisplay-Player-Windows-x64.zip -Algorithm SHA256` 核对。

```
a41d80bb1ee3dd27d93842d4ec6532f0333dd3a41fb80fdcaf5ef38cb0eab2b7
```

[升级说明](README.md#一键更新) · [验收记录](ACCEPTANCE.md#v250-公开版) · [更新脚本](https://raw.githubusercontent.com/Jerry-Tang95/smart-display-control/v2.5.0/portable/Update.cmd)

## v2.4.0 · 场景素材库预览与多选

2026-12-29　[Windows x64 免安装包](https://github.com/Jerry-Tang95/smart-display-control/releases/download/v2.4.0/SmartDisplay-Player-Windows-x64.zip) · [GitHub Release](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v2.4.0) · [对比 v2.3.0](https://github.com/Jerry-Tang95/smart-display-control/compare/v2.3.0...v2.4.0)

- 在“场景管理 → 编辑 → 从素材库添加”中看封面选素材。点图片可放大，点视频可静音试播、拖动进度。预览只在当前浏览器中播放，不影响大屏。
- 支持按名称、标签、文件夹和类型查找，勾选“只看未添加”可排除清单中已有的素材。切换文件夹保留选择，按勾选顺序加入清单，支持整批撤销。
- 清单缩略图可以再次打开核对。保存前保留修改中的场景名称、图片时长和逐条配乐。已上传并启用的素材可直接使用。
- 沿用数据库版本 3。v2.2.0 和 v2.3.0 可直接双击原目录中的 `Update.cmd`。v2.1.0 首次升级时先把下方的更新脚本放到 `Start.cmd` 旁。更新后刷新后台。
- 打包时清理已移除的命令行工具对应的安装记录，支持固定 ZIP 时间戳，便于复核发布包校验值。

`SmartDisplay-Player-Windows-x64.zip` 共 80,874,762 字节。用 PowerShell 运行 `Get-FileHash .\SmartDisplay-Player-Windows-x64.zip -Algorithm SHA256` 核对。

```text
05edd223a4bbe814d80baa7969596fb583e2f3f5644d4a5a28d00000d07a6246
```

[操作说明](README.md#看画面选素材) · [验收记录](ACCEPTANCE.md#v240-公开版) · [更新脚本](https://raw.githubusercontent.com/Jerry-Tang95/smart-display-control/v2.4.0/portable/Update.cmd)

## v2.3.0 · 素材多选与文件夹批量清理

2026-12-28　[Windows x64 免安装包](https://github.com/Jerry-Tang95/smart-display-control/releases/download/v2.3.0/SmartDisplay-Player-Windows-x64.zip) · [GitHub Release](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v2.3.0) · [对比 v2.2.0](https://github.com/Jerry-Tang95/smart-display-control/compare/v2.2.0...v2.3.0)

- 管理员可在“素材管理”勾选多份素材，或筛选文件夹后使用“全选当前结果”。搜索词和类型筛选会影响选中范围。确认前可取消。
- 提交时重新核对当前播放、场景（包括停用场景）、展厅草稿和已发布资料。跳过正在使用的素材，列出引用位置。已停用且无引用的素材可清理。
- 删除成功后同步清理素材文件、普通缩略图和高清封面。结果窗口单独列出未能清理的文件。
- 已有 v2.2.0 的播放电脑可直接双击原目录的 `Update.cmd`。一键更新会自动备份并保留数据、院标与自定义启动脚本。请安排在非接待时段。

### 下载校验

`SmartDisplay-Player-Windows-x64.zip` 共 80,866,450 字节。用 PowerShell 运行 `Get-FileHash .\SmartDisplay-Player-Windows-x64.zip -Algorithm SHA256` 核对。

```text
23d605b8151b1af00096d76af9c9d6d2b32fa07fc4436a047931a05d194d4f6b
```

[操作说明](README.md#批量删除素材) · [验收记录](ACCEPTANCE.md#v230-公开版) · [更新脚本](https://raw.githubusercontent.com/Jerry-Tang95/smart-display-control/v2.3.0/portable/Update.cmd)

## v2.2.0 · 一键更新、展厅高清封面与场景删除

2026-12-28　[Windows x64 免安装包](https://github.com/Jerry-Tang95/smart-display-control/releases/download/v2.2.0/SmartDisplay-Player-Windows-x64.zip) · [GitHub Release](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v2.2.0) · [对比 v2.1.0](https://github.com/Jerry-Tang95/smart-display-control/compare/v2.1.0...v2.2.0)

**从 v2.1.0 更新**　[下载 Update.cmd](https://raw.githubusercontent.com/Jerry-Tang95/smart-display-control/v2.2.0/portable/Update.cmd)，放在原播放器的 `Start.cmd` 同一目录。播放电脑能访问 GitHub 时，双击检查并升级。请安排在非接待时段，更新会短暂停播。升级后刷新后台，重新进入展厅查看高清封面。

- Windows 免安装包新增 `Update.cmd`，双击检查 GitHub 最新正式版，自动校验附件、备份、更新并恢复播放状态。保留本机素材、配置、院标和自定义启动脚本。
- 展厅项目、案例等资料的图片和视频封面使用最长边 1920 像素的高清缩略图。服务启动后在后台补生成旧素材的封面，保留原件、原关联和素材库的小图。
- 管理员可在场景管理中删除场景及播放清单。已关联的计划（含停用）、当前播放、默认和待机场景须先解除引用。素材和音乐保留。

### 下载校验

`SmartDisplay-Player-Windows-x64.zip` 共 80,865,022 字节。用 PowerShell 运行 `Get-FileHash .\SmartDisplay-Player-Windows-x64.zip -Algorithm SHA256` 核对。

```text
16789c987b776ff5800b3e29ea51dfa64e2810b1d0578dd2764cc7d3c62dc30e
```

[播放端说明](portable/Player.md) · [公开包验收](ACCEPTANCE.md#v220-公开版)

## v2.1.0 · 展厅查找、手机跳播与全天排期

2026-12-27　[Windows x64 免安装包](https://github.com/Jerry-Tang95/smart-display-control/releases/download/v2.1.0/SmartDisplay-Player-Windows-x64.zip) · [GitHub Release](https://github.com/Jerry-Tang95/smart-display-control/releases/tag/v2.1.0) · [对比 v2.0.0](https://github.com/Jerry-Tang95/smart-display-control/compare/v2.0.0...v2.1.0)

**升级前先备份。** 在旧版中创建备份并停服，保留旧目录。新版解压到新目录，复制完整的 `data` 及获准使用的院标后再启动。首次启动会迁移到数据库版本 3。[完整升级步骤](README.md#从旧版升级)

### 播控、编排与维护

- 播放电脑可以直接选场景。轻触轮播画面显示“切换场景”按钮，再点按钮展开列表。展厅内可从顶栏打开，长名称保留末尾的识别信息。切换到另一场景时需工作人员验证。
- 播控中心显示下一条、接管倒计时、当前队列位置和断线状态。手机可按序号或名称查找，预览后明确选择“从这条播放”。过期选择和大屏未同步时禁止跳播。
- “播放计划”增加按日期、时间和优先级查看的全天预览。新增素材勾选建场景、批量图片时长、按序移动、定位重名条目、20 步清单撤销和关闭前提醒。
- 上传队列可暂停、继续和只重试未完成项。通过本人短期上传回执处理响应丢失。管理端资料编辑支持查找和筛选。
- “设备管理”增加播放自检、引用追踪和内网管理地址二维码。“系统设置”支持独立校验备份和补回匹配的缺失文件。完整恢复失败时回滚新文件及配对变更。
- 区分数据库读快照和写事务，控制指令提交后立即通知播放端。按需加载目录和场景，改善断流恢复和视频卡住后的处理。自定义端口通过本包进程记录核对。
- 源码安装与免安装包固定项目使用的 SQLite 3.55.0。离线安装需同时准备 SQLite 官方压缩包。升级时自动迁移至数据库版本 3，回退请使用保留的旧目录和升级前数据。

### 展厅互动

- 大屏新增“查找资料”和“本轮浏览”。跨四栏筛选，支持科室与颌面子分类，返回时恢复位置。搜索和最近浏览只保留在本轮内存。
- “互动体验”可横滑、转动外圈或用方向键切换，竖滑预览头模、表情、花瓣和图册。保留四个直达入口。摄像头仍需顾客每次确认。
- 案例、医生多组列表和医院介绍可在松手前预览相邻内容。进入详情和返回列表时保留选中位置，支持系统减少动态效果。
- 修复隔空导览挥手翻页后，手掌停在照片上意外开启放大镜、导致反向挥手失效的问题。

### 下载校验

安装包 `SmartDisplay-Player-Windows-x64.zip` 共 80,855,714 字节。可用 PowerShell 运行 `Get-FileHash .\SmartDisplay-Player-Windows-x64.zip -Algorithm SHA256` 核对。

```text
b7bda74493cd7fc36b70b326c6a58d8f7a674272b61c68f3539c09e91cd9bf16
```

[播放端说明](portable/Player.md) · [评审与性能实测](REVIEW.md) · [公开包与升级验收](ACCEPTANCE.md#v210-公开版)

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
