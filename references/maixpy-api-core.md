# MaixPy API 硬规则(MaixCAM Pro / MaixCAM2 通用)

生成 MaixCAM 系代码前必读。全部写法核验自 Sipeed 官方文档(2026-07 版);
标"待核验"的调用必须注明假设或改为最小验证代码。禁止混入 OpenMV(`sensor.snapshot()`)、
K210、CanMV(`from media.sensor import *`)写法——那是 K230 的,见 `k230-canmv-api.md`。

## 标准骨架

```python
from maix import camera, display, image, app, time

cam = camera.Camera(320, 240)            # 默认 RGB888;灰度: image.Format.FMT_GRAYSCALE
disp = display.Display()
while not app.need_exit():               # 主循环条件固定用这个
    img = cam.read()
    disp.show(img)
```

- 模块全部从 `maix` 导入:`camera, display, image, app, time, uart, pinmap, gpio, pwm, touchscreen, nn, err, sys`。
- 轮询循环必须 `time.sleep_ms(1)` 释放 CPU(纯视觉主循环由 cam.read 阻塞,可不加)。
- 板型分支:`sys.device_id() == "maixcam2"`(官方推荐写法,API 两代通用,差异在引脚)。
- 无屏调试:`display.send_to_maixvision(img)`。

## Camera 要点

```python
cam = camera.Camera(640, 480, image.Format.FMT_RGB888, fps=60, buff_num=3)
cam.skip_frames(30)                      # 跳过开头不稳定帧(暖机)
cam.exposure(1000); cam.gain(100)        # 设置后自动进入手动曝光(单位/范围官方未说明,待核验)
cam.exp_mode(camera.AeMode.Auto)         # 恢复自动曝光
cam.awb_mode(camera.AwbMode.Manual)      # 手动白平衡
cam.set_wb_gain([0.134, 0.0625, 0.0625, 0.1239])  # [R,Gr,Gb,B];MaixCAM2 参考 [0.0682,0,0,0.04897]
cam.awb_mode(camera.AwbMode.Auto)
cam.luma(50); cam.constrast(50); cam.saturation(50)  # 注意官方拼写就是 constrast
cam.hmirror(1); cam.vflip(1)
```

- 分辨率必须偶数;≤720p 时 MaixCAM 默认 80fps,>720p 强制 30fps。
- 激光/颜色题先锁曝光和白平衡再调阈值,否则阈值随光照漂移。
- `buff_num=1` 可减小延迟(闭环控制场景),MaixCAM 最低仍约 30ms。
- 帧率切换(80↔30fps)有几个像素偏移,严格坐标题换帧率后要重标定。

## 视觉 API(传统路线主力)

```python
# 找色块:LAB 阈值 [[L_MIN,L_MAX,A_MIN,A_MAX,B_MIN,B_MAX]],可多组
thresholds = [[0, 80, 40, 80, 10, 80]]           # 红;绿[0,80,-120,-10,0,30];蓝[0,80,30,100,-120,-60]
blobs = img.find_blobs(thresholds, roi=[x,y,w,h], pixels_threshold=500, area_threshold=500)
for b in blobs:
    x, y, w, h = b[0], b[1], b[2], b[3]          # 文档只确认下标访问;cx 自己算 x+w//2

# 巡线:返回 Line 对象列表(通常 1 条)
lines = img.get_regression(thresholds, area_threshold=100)
for a in lines:
    a.x1(); a.y1(); a.x2(); a.y2()
    theta = a.theta()                             # 与 y 轴夹角
    theta = (270 - theta) if theta > 90 else (90 - theta)  # 官方转 x 轴夹角写法
    rho = a.rho()
# 提速:灰度相机 + 低分辨率;灰度时阈值只有 [L_MIN,L_MAX] 生效

# 二维码
for qr in img.find_qrcodes():
    qr.x(); qr.y(); qr.payload(); qr.corners()
detector = image.QRCodeDetector()                 # v4.7.8+ 硬件加速,320x224 可 60fps,占 NPU
qrcodes = detector.detect(img)

# AprilTag:官方建议缩小图检测再映射坐标
small = img.resize(160, 120)
for t in small.find_apriltags(families=image.ApriltagFamilies.TAG36H11):
    t.id(); t.corners(); t.rotation()             # rotation 弧度
    t.x_translation()                             # 位姿平移,测距需标定系数
```

绘制:`draw_rect/draw_line/draw_circle/draw_cross/draw_string/draw_arrow`,
颜色 `image.COLOR_RED` 或 `image.Color.from_rgb(r,g,b)`。中文需 `image.load_font` 加载 otf。
屏幕↔图像坐标映射:`image.resize_map_pos(...)` / `resize_map_pos_reverse(...)`(触摸 UI 必用)。

## UART(对接 MSPM0,协议见 templates/uart-protocol.md)

```python
from maix import uart, pinmap, sys, err

if sys.device_id() == "maixcam2":
    pins = {"A21": "UART4_TX", "A22": "UART4_RX"}; device = "/dev/ttyS4"
else:  # maixcam / maixcam_pro
    pins = {"A19": "UART1_TX", "A18": "UART1_RX"}; device = "/dev/ttyS1"
for pin, func in pins.items():
    err.check_raise(pinmap.set_pin_function(pin, func), f"set {pin} failed")
serial = uart.UART(device, 115200)
serial.write_str("X10Y-5Z1E")            # str 用 write_str,bytes 用 write
data = serial.read()                      # 无数据返回 b'';read(len,timeout) 可阻塞
```

硬规则:
1. **MaixCAM/Pro 通信用 UART1**(A19/A18, /dev/ttyS1)。UART0(A16/A17)是系统日志口,
   开机会打印日志,且 **A16 上电被拉低会无法开机**——接下位机严禁默认用 UART0。
2. **MaixCAM2 通信用 UART4**(A21/A22, /dev/ttyS4)或 UART2(B0/B1, /dev/ttyS2);
   UART0 是系统终端。UART1/3 引脚官方未给(待核验)。
3. `read()` 轮询与 `set_received_callback()` 回调**互斥**,设了回调再 read 会出错。
4. 波特率全系验证可靠的是 115200;共地、TX/RX 交叉是接线铁律;IO 全 3.3V,禁 5V 直连。
5. 串口是字节流:粘包/拆包/超时由协议层处理,单帧带帧头帧尾(见协议模板)。

## GPIO / PWM(执行指示、舵机)

```python
from maix import gpio, pwm, pinmap, err, sys
# LED/蜂鸣器
pin, gname = ("A6", "GPIOA6") if sys.device_id() == "maixcam2" else ("A14", "GPIOA14")
err.check_raise(pinmap.set_pin_function(pin, gname), "set pin failed")
led = gpio.GPIO(gname, gpio.Mode.OUT); led.toggle()
# 舵机 50Hz, 2.5%~12.5%
err.check_raise(pinmap.set_pin_function("A19", "PWM7"), "set pinmap failed")
servo = pwm.PWM(7, freq=50, duty=7.5, enable=True)
```

- MaixCAM/Pro:官方 pwm.md 称 WiFi 占 SDIO1 时 PWM4~9 不建议用,但官方舵机例程
  就用 PWM7——矛盾,**上板实测为准**(不用 WiFi 时通常可用);A19 与 UART1_TX 复用,
  同时要串口+舵机时换引脚。
- MaixCAM2:默认 4 个 PWM 可用;PWM6 与照明 LED(B25)二选一。
- 触摸屏:`ts = touchscreen.TouchScreen(); x, y, pressed = ts.read()`,按下→抬起算一次点击。

## nn(YOLO 推理,详细部署链见 yolo-deployment.md)

```python
from maix import nn
detector = nn.YOLOv5(model="/root/models/xxx.mud", dual_buff=True)
# nn.YOLOv8 >=4.3.0 | nn.YOLO11 >=4.7.0 | nn.YOLO26 >=4.12.5;版本不足禁止输出对应类
cam = camera.Camera(detector.input_width(), detector.input_height(), detector.input_format())
objs = detector.detect(img, conf_th=0.5, iou_th=0.45)
for obj in objs:
    obj.x; obj.y; obj.w; obj.h; obj.class_id; obj.score   # 属性访问(与 blob 下标访问不同)
```

- `dual_buff=True`(默认)帧率约翻倍,但 **detect() 返回上一帧的结果**;
  瞄准/测量/严格闭环用 `dual_buff=False` 或显式补偿一帧延迟。
- 单帧模型结果不得直接触发执行机构动作;先过候选→连续确认→缓存→丢失状态机。

## 高频错误清单(输出代码前自检)

1. blob 用 `.cx()` 方法(OpenMV 写法)——MaixPy 用下标 `b[0..3]`;
   反之 nn 检测结果用属性 `obj.x` 不是下标。
2. `while True:` 代替 `while not app.need_exit():` ——IDE 停止按钮失效。
3. UART0 当通信口(见上)。
4. 忘记 pinmap 直接开 UART1/PWM——引脚功能未映射。
5. LAB 阈值写成 RGB/HSV 数值范围。
6. dual_buff 开着做瞄准闭环,把上一帧结果当当前帧。
7. `cam.exposure()` 之后以为还是自动曝光(调用即切手动)。
8. 混入 `import sensor`、`sensor.snapshot()`、`lcd.display()`(OpenMV/K210 写法)。

## 待核验(引用时注明)

- find_line(多线检测)参数与返回:官方教程只提名字。
- find_qrcodes 的解码器参数名:文档表格 `qrcoder_type` vs 示例 `decoder_type`,以示例为准。
- blob 对象除下标外的方法集;exposure/gain 的单位与范围。
- MaixCAM2 的 UART1/UART3 引脚;maix protocol 在 MaixCAM2 的默认串口。
- MaixCAM/Pro 终端默认密码(MaixCAM2 为 root/sipeed)。
