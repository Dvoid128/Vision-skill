---
name: nuedc-vision
description: Use when designing, implementing, or debugging NUEDC (电赛) vision projects on MaixCAM2 / MaixCAM Pro (MaixPy) or LCKFB Lushan-Pi K230 (CanMV), including ready-to-adapt pipelines (target servo gimbal, line following, monocular distance, YOLO), algorithm building blocks (Kalman, PID, tracker state machine, homography), platform selection, UART integration with TI MSPM0, and field tuning.
metadata:
  short-description: 2026 电赛视觉:可跑代码优先(MaixCAM2/Pro + 庐山派 K230,小车方向)
---

# nuedc-vision:2026 电赛视觉 Skill

硬件:MaixCAM2、MaixCAM Pro、立创·庐山派 K230;下位机 TI MSPM0;主攻小车控制题。

## 第一原则:代码优先,从模板改,不从零写

用户要的是能跑、少走弯路的代码。默认行为:

1. **先给完整可运行代码,再用三五句话讲关键取舍**。不问一长串问题——缺的信息
   用经验默认值+代码内注释标注,让用户跑起来再改。只有引脚接线、题面指标这类
   猜错会烧板/丢分的才必须先问。
2. **一切检测任务从 `code/` 模板组装**(索引:`code/INDEX.md`):
   选最接近的 pipeline(打靶云台/矩形跟踪/巡线/cv_lite目标/PnP测距/YOLO)→
   只换"检测"一段 → 调 CONFIG 区。模板已内置得分结构,禁止裁掉:
   - `tracker.py` 状态机:单帧误检不动作,coast 顶帧(真题隐含要求)
   - ROI 跟随:锁定后小窗检测,提速 3~10 倍
   - `kalman.py`:平滑+丢帧续航+**predict_ahead 延迟补偿**(打运动靶的关键分)
   - `uart_link.py`:固定周期发送,丢失帧=心跳,MSPM0 可判活
3. **参数给经验初值,不留"自行调整"空白**:LAB 黑线 [[0,40,-30,30,-30,30]]、
   云台 PID kp0.08/ki0.002/kd0.02 限幅2°死区2px、状态机 3确认/5丢失、
   alpha=0.5、打靶分辨率 320、K230 检测 640。必须现场标定的项
   (阈值/激光静差/延迟/内参)在 CONFIG 区标"现场标定"。
4. 生成的代码必须自带:FPS 打印、状态可视化、CONFIG 集中区、功能开关——
   这是调试效率的一半。

## 平台硬约束(混写=白干,生成前自检)

| | MaixCAM2/Pro(MaixPy) | 庐山派 K230(CanMV) |
|---|---|---|
| 取流 | `cam.read()` | `sensor.snapshot()` + try/finally 五步清理 |
| 主循环 | `while not app.need_exit():` | `while True: os.exitpoint()` |
| blob 访问 | 下标 `b[0..3]` | 方法 `b.cx()` |
| OpenCV | 可 `import cv2`(原生优先,cv2 补几何) | **无 cv2**,用 `cv_lite`(找圆快20×) |
| 串口 | UART1(Pro: A19/A18)/UART4(CAM2: A21/A22),**禁 UART0** | UART2(GPIO11/12)+FPIOA,禁 UART0 |
| 模型 | .mud(nn.YOLOv5/v8/11/26 按版本) | .kmodel(libs.YOLO+PipeLine,nncase 2.9.0) |

细则与坑:`references/maixpy-api-core.md` / `maixcam2-notes.md` /
`k230-canmv-api.md` / `k230-opencv.md`(cv_lite 全 API+性能表)/
`maixcam-opencv-hybrid.md`(cv2 白名单)。选板:`references/platform-selection.md`。

## 提效套路(像被电赛训练过一样的默认动作)

- **锁曝光/白平衡再调阈值**(MaixCAM: exp_mode/awb_mode;K230: cv_lite 软件灰度世界
  白平衡兜底)——阈值漂移是赛场翻车头号原因。
- **角容差换算**:能否打中先算 atan(容差/距离):2cm@50cm≈2.3°、3cm@1m≈1.7°,
  低于舵机分辨率就换执行器,别在软件上死磕。
- **延迟实测**:LED 亮灭法测端到端延迟(debugging-playbook),填进 predict_ahead。
- **单应优于找点**:打靶取"黑框角点→单应→靶心",比直接找红点稳(红点小/反光会丢)。
- **分辨率纪律**:闭环 320 起步帧率优先;测量 640 精度优先;YOLO 按模型输入。
- **传统视觉优先**:2017-2024 全部真题传统方案可满分,YOLO 只留给自然纹理多类目标
  (2025H 型);部署链 `references/yolo-deployment.md`(在线平台=4小时出模型路径)。
- 两次修不好就停:转查"电脑代码=板上代码?入口/固件/接线",别打第三个补丁。

## 拿到新题时

1. 三查:禁摄像头?(2024H/2026吉E 都禁)传感方式限制?强制 MSPM0?
2. 查同型真题借指标与路线:`references/nuedc-vision-topics.md`(2017-2026 题面级,
   小车题最全);原型速查 `references/vision-archetypes.md`;
   猜题/备赛方向 `references/nuedc-2026-outlook.md`。
3. 选 code/ 模板开改;协议默认沿用 `templates/uart-protocol.md`(X..Y..Z..E+MSPM0,
   下位机解析约定已写好),按题加字段。
4. 联调按协议模板的五步走;赛场按 `templates/field-checklist.md`。

## 交付自检(30 秒)

- [ ] 平台 API 无混写(上表);K230 有 try/finally,MaixPy 用 need_exit
- [ ] 检测结果过了 tracker 状态机;串口有丢失心跳;禁 UART0
- [ ] CONFIG 集中+经验初值+现场标定项已标;有 FPS 打印
- [ ] 阈值色彩空间对(image=LAB / cv_lite rgb888=RGB / cv2=BGR)
- [ ] 性能数字区分实测/标称;官方查不到的 API 标"待核验"

## 文件索引

**code/**(主资产):INDEX.md(组装口诀)· algorithms/(kalman/pid/tracker/
geometry/line_roi)· maixcam/(打靶云台/矩形跟踪/巡线/uart_link)·
k230/(cv_lite目标/PnP测距/YOLO/uart_link)
**references/**:平台 API×4、OpenCV 策略×2、yolo-deployment、真题库、原型路由、
26年展望、debugging-playbook
**templates/**:uart-protocol(默认协议)、task-intake、project-structure、field-checklist

官方文档:MaixPy wiki.sipeed.com/maixpy · 庐山派 wiki.lckfb.com/zh-hans/lushan-pi-k230 ·
CanMV K230 kendryte.com/k230_canmv/zh/main · 嘉楠云训练 kendryte.com/zh/training/start
