# 平台选型:MaixCAM2 / MaixCAM Pro / 庐山派 K230

拿到题面后的第一个工程决策。先按本表淘汰,再按任务匹配,最后按团队熟练度定夺。
所有性能数字来源见 `maixcam2-notes.md` / `k230-canmv-api.md`;未实测项已标注。

## 三板速查表

| 项目 | MaixCAM Pro | MaixCAM2 | 庐山派 K230(标准版) |
|---|---|---|---|
| SoC / NPU | 算能 SG2002,1T INT8(仅卷积) | 爱芯 AX630C,3.2T INT8(支持 Transformer) | 嘉楠 K230,6T INT8(KPU) |
| CPU | 1GHz 单核(RISC-V/A53 二选一) | 1.2GHz A53 ×2 | 1.6GHz C908 + 800MHz 小核 |
| 内存 | 256MB(视觉+系统共用,紧张) | 1GB / 4GB | 1GB LPDDR4 |
| 系统/语言 | Linux + MaixPy | Linux(Ubuntu) + MaixPy | RT-Smart + CanMV MicroPython |
| 屏幕 | 自带 2.4 寸 640x480 触摸 | 自带 2.4 寸 640x480 触摸 | 无屏(VIRT 回传 IDE / 3.1寸屏扩展板) |
| 摄像头 | GC4653,720p@80fps | OS04D10 2K / SC850SL 4K@60 | GC2093 1080p@60(小镜头**定焦70cm**) |
| YOLO 部署 | .mud+cvimodel(tpu-mlir) | .mud+axmodel(Pulsar2) | .kmodel(nncase 2.9.0 / 嘉楠云平台) |
| OpenCV | 板端可 `import cv2`(有性能代价) | 同左(A53 双核跑 cv2 更从容) | ❌ 无 cv2;用 **cv_lite** 加速模块替代 |
| 曝光/白平衡手控 | ✅ cam.exposure/awb_mode | ✅ 同左 | ⚠️ 存疑(嘉楠手册有 API/立创FAQ说没开放),用 cv_lite 软件白平衡兜底 |
| IDE / 部署 | MaixVision | MaixVision | CanMV IDE / VS Code CanMV 扩展 |
| 生态成熟度 | 高(电赛用户量大) | 新(2026年初上市,资料少) | 高(嘉楠+立创双文档) |

## 按任务类型的推荐

**小车巡线 + 打靶/标志识别(本队主线)**
- 首选 **MaixCAM Pro**:自带屏方便赛场调参,find_blobs/get_regression 巡线生态成熟,
  UART1 直连 MSPM0 经过验证(25年E题已用)。
- 需要**高帧率找圆/找矩形**(激光斑、靶环、钢球)且用 K230 时:cv_lite 找圆 24fps、
  找矩形 38fps(OpenMV式 image 只有 1.2/4.6fps)——K230 必须走 cv_lite 路线。

**需要 YOLO 的语义识别(动物/复杂目标,参照 2025H)**
- 首选 **MaixCAM2**:YOLO11n@640 官方标称 113fps(纯模型,端到端待实测),
  640x480 输入从容;还独占 YOLO World(免训练开放词汇,应急用)。
- **K230** 次之:6T 算力充足,嘉楠云平台在线训练是"赛前 4 小时出模型"最快路径;
  但注意 PipeLine(YOLO)与 OpenMV image(传统视觉)是两套数据流,混用要走双通道写法。
- MaixCAM Pro 只适合 320x224 小输入的轻量检测(256MB 内存是硬约束)。

**单目测量(参照 2025C/2020G)**
- **K230 + cv_lite** 有现成积木:`rgb888_pnp_distance_from_corners` 一次调用完成
  "找最大矩形→角点→PnP解距离";`rgb888_undistort` 去畸变。
- MaixCAM 系走 cv2 混合写法(solvePnP/findHomography),见 `maixcam-opencv-hybrid.md`。

**云台伺服打靶(参照 2025E/2023E/2026吉林D)**
- 帧率和延迟是胜负手。MaixCAM Pro 720p@80fps 摄像头 + 低分辨率 find_blobs 是稳妥组合;
  K230 用 cv_lite 灰度 find_blobs 90fps 也可。两者都够,按熟练度选。

**无人机机载(若跨界支援飞机组)**
- 重量/供电敏感:三板都可机载。MaixCAM2 算力最强适合 YOLO 巡查类;
  注意庐山派脱机供电官方推荐 12V GH1.25-2P 口(可直接 3S 锂电),机载电源要规划。

## 淘汰规则(先于一切偏好)

1. 题面**禁止摄像头**(2024H/2026吉林E 均明文禁)→ 视觉板整体不上车,资源转向云台/测量端。
2. 题面**禁 PC** 是常态(2021D/2023E/2025C/2025H)→ 三板都合规,但地面站也必须嵌入式。
3. 需要屏显调参而 K230 无屏扩展板未购 → 用 MaixCAM 系或改 VIRT+IDE 调参(赛场可能无电脑,注意)。
4. 内存:MaixCAM Pro 256MB 跑大分辨率 YOLO 必炸;Lite-K230D 128MB 只跑轻量例程。
5. 团队只熟一块板且时间 < 2 周 → 用熟的那块,不换平台。

## 双板协同的标准分工

电赛常见"视觉板 + MSPM0 下位机"双芯片架构(2021F/2022C/2025E 满分主流):
- 视觉板只做感知,输出目标偏差/状态帧(见 `templates/uart-protocol.md`);
- MSPM0 做电机/舵机闭环、状态机、显示与按键;
- 巡线优先灰度/红外阵列给 MSPM0,摄像头留给打靶/识别(2025E 题面即这么分,
  且要求 MSPM0 与瞄准模块电源独立、各带开关和 LED 指示——做成默认设计)。
