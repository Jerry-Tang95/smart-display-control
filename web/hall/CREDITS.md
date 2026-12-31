# 广大医院互动展厅 · 资料与许可

## 展示口径

- 本展厅按院方指定的颌面外科、整形外科、无创科、皮肤科组织。栏目名是顾客导航，不代替执业登记科目。其他同名机构的业务、宣传语和人员未纳入。
- 西湾路地址、前身和运营时间来自[广州市生态环境局公开的广州广大医院扩建项目材料，第 28 页](https://sthjj.gz.gov.cn/attachment/7/7292/7292919/8971428.pdf#page=28)和[项目公示](https://sthjj.gz.gov.cn/hjgl/jsxm/hpspqgs/content/post_9002004.html)。1973 年指前身，2011 年 4 月为现址运营时间。未以扩建计划推断现有设施。
- 内置案例为光线、角度、表情或取景不同的 AI 观察示意。项目题目是面诊沟通示例，具体服务由医院核实。虚拟人物仅示范科室导航。真实医生的姓名、职称、医师照片、许可范围、出诊及具体项目均须独立核对。图像记录见 [art/ORIGIN.md](art/ORIGIN.md)。
- 本机版沿用院方提供的「广大医院·口腔颌面外科」组合标识，透明 PNG 按原比例显示。深色背景使用反白样式，浅色背景保留原色。院标不随源码分发，也不属于以下模型或软件许可。院方替换文件时须确认相应展示授权。

## 寄语

- 手写字体 [Long Cang](https://github.com/google/fonts/tree/main/ofl/longcang) 来自 Google Fonts。Copyright 2018 The Long Cang Project Authors。原版 LongCang-Regular.ttf 随程序以 `letters/LongCang.ttf` 提供，采用 [SIL Open Font License 1.1](letters/OFL.txt)。字体和[四款信封](art/ORIGIN.md)均在本机加载。

## 红包抽奖

- 奖品图库在四款经典图案之外提供[20 款原创奖品示意图](art/PRIZE-PROMPTS.md)，由内置 image_gen 生成。所有图片均供演练与配置参考。代金券和体验卡图案不含实际券码或面额。
- 「今日花开」使用本项目的[原创活动插图](art/ORIGIN.md)和系统字体。`lottery/silk.js` 与 `lottery/motion.js` 分别使用 WebGL 2 和 Canvas 2D 实时绘制绸面与木棉，纸声和铃声由 Web Audio 合成，无外部模型、音频或字体下载。礼盒、杯垫和书签为虚构示例，活动方须核对自选图片和实际奖品后再发布。

## 三维科普模型

“整体轮廓”使用 Blender Studio 发布的独立头部雕塑 [Head (Sculpting) — Realistic by Dan Ulrich](https://commons.wikimedia.org/wiki/File:Head_(Sculpting)_-_Realistic_by_Dan_Ulrich_(CC0).stl)，[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。原始 84,544,084 字节 STL 由 tools/pack-sculpture.py 核验文件并简化为 69,000 个三角面，前端用程序添加眼球几何、雕塑材质和等高线。这一视图与骨骼视图分别使用独立通用素材，没有配准或测量功能。

BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International.

[许可](https://creativecommons.org/licenses/by/4.0/) · [原始数据](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html) · [原始授权页](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html) · [OMF Atlas](https://github.com/zuxine/OMFAtlas) · [Human Atlas](https://github.com/ashemag/human-atlas/tree/7a383d3ee2759e3ddf157c704fb8814fd0c50bcb)

本项目从已有 OMF Atlas 数据副本选择 BodyParts3D 4.0 的皮肤、外耳、左右颧骨、左右上颌骨、下颌骨及周围颅骨。源数据已做坐标转换及颈部裁剪，外耳来自 Human Atlas 简化网格。使用 tools/pack-head.mjs 重新居中并量化坐标和索引，在浏览器中平滑、着色、分层并调整显示比例。仅为通用教学示意，和人物照片没有对应关系。没有使用患者检查数据。著作权人与许可人未为本展厅背书。

## 本机视觉识别

[MediaPipe](https://github.com/google-ai-edge/mediapipe) © The MediaPipe Authors. Apache License 2.0，全文见 [vision/LICENSE](vision/LICENSE)。

- 前端运行时来自 [@mediapipe/tasks-vision 0.10.21](https://www.npmjs.com/package/@mediapipe/tasks-vision/v/0.10.21) 的 vision_bundle.cjs（改名为 bundle.js）、wasm 下的 SIMD 和非 SIMD 加载器与二进制。未更改其实现。仅在选择开启摄像头后按需加载。
- [Face Landmarker](https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task) float16/1，SHA-256 64184E229B263107BC2B804C6625DB1341FF2BB731874B0BCC2FE6544E0BC9FF。
- [Hand Landmarker](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task) float16/1，SHA-256 FBC2A30080C3C557093B5DDFC334698132EB341044CCEE322CCF8BCF3607CDE1。模型按原样使用，参见[模型许可说明](https://github.com/google-ai-edge/mediapipe-samples/issues/407)。
- 界面图标沿用项目内的 Lucide 字体，许可见 [../package/LICENSE](../package/LICENSE)。

## Human Atlas MIT notice

Copyright (c) 2026 ashemag

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
