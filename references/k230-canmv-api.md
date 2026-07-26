# 庐山派 K230 CanMV API 硬规则

生成 K230 代码前必读。写法核验自嘉楠 k230_canmv_docs 与立创庐山派 Wiki(2026-07)。
K230 与 MaixPy 是**两套完全不同的 API**,高危混写点见文末。OpenCV 能力见 `k230-opencv.md`。

## 板卡与固件(先分清)

- 庐山派双板:**标准版 K230**(1GB,USB HOST)/ **Lite-K230D**(128MB SiP)。
  固件不可混用:`CanMV_K230_LCKFB_*.img` / `CanMV_K230D_Lushanpi_Lite_*.img`。
  代码内识别:`os.uname()[-1] == "k230_canmv_lckfb"` 为标准版(官方例程写法)。
- cv_lite / 新版 YOLO 等特性需 daily_build 或 PreRelease 固件;IDE 连不上先升固件。
- 摄像头 GC2093(默认 CSI2 口):标准套餐**小镜头定焦 70cm**——近距识别(<50cm)
  需拧镜头重对焦或换 M12 调焦版(FOV 也更大:D95° vs D73°)。
- 无屏。调试用 `Display.VIRT` 回传 IDE;赛场脱机建议配 3.1 寸屏扩展板(ST7701 800x480)。
- 脱机供电:官方强烈建议 GH1.25-2P **8~24V 口(推荐 12V,可直接 3S 锂电)**;
  板+屏约 700mA,普通电脑 USB 口不够。离线自启:脚本存 `/sdcard/main.py`。

## 标准骨架(必须 try/finally,顺序严格)

```python
import time, os, gc
from media.sensor import *
from media.display import *
from media.media import *

sensor = None
try:
    sensor = Sensor(id=2, width=640, height=480)     # 庐山派默认摄像头在 CSI2
    sensor.reset()                                    # 构造后必须先 reset
    sensor.set_framesize(width=640, height=480, chn=CAM_CHN_ID_0)
    sensor.set_pixformat(Sensor.RGB565, chn=CAM_CHN_ID_0)  # find_* 系只认 RGB565/GRAYSCALE
    Display.init(Display.VIRT, width=640, height=480, fps=60)   # 无屏;有屏换 ST7701
    MediaManager.init()                               # 必须在所有 Sensor/Display 配置之后
    sensor.run()                                      # 必须在 MediaManager.init 之后
    while True:
        os.exitpoint()                                # 必须有,否则 IDE 停不下来
        img = sensor.snapshot(chn=CAM_CHN_ID_0)
        # ... 视觉处理 ...
        Display.show_image(img)
        gc.collect()
except KeyboardInterrupt:
    pass
finally:                                              # 官方清理顺序,务必照抄
    if isinstance(sensor, Sensor):
        sensor.stop()
    Display.deinit()
    os.exitpoint(os.EXITPOINT_ENABLE_SLEEP)
    time.sleep_ms(100)
    MediaManager.deinit()
```

异常退出不释放媒体资源会导致下次运行失败——这是 K230 最高频的"玄学故障"根源。

## image 模块(OpenMV 移植版)

- **find_* 系只支持 GRAYSCALE/RGB565**;RGB888 通道的图不能直接 find_blobs。
- Blob/对象属性是**方法调用**:`b.cx() b.cy() b.x() b.w() b.rect() b.area()`
  (与 MaixPy 的下标访问相反,混写即错)。
- 常用:`find_blobs([LAB六元组], pixels_threshold=, area_threshold=, merge=True)`、
  `get_regression()`(巡线)、`find_lines/find_line_segments/find_circles/find_rects`、
  `find_qrcodes/find_apriltags(families=image.TAG36H11)/find_barcodes/find_datamatrices`、
  `find_template`(仅灰度)。注意 K230 的 find_rects 阈值语义与 cv_lite 版不同,
  高对比矩形优先 cv_lite(快 5-8 倍,见 k230-opencv.md)。
- `draw_string_advanced(x, y, size, "中文OK", color=...)` 支持中文(draw_string 不支持)。
- 与 ndarray 互转(cv_lite/ulab 用):`img.to_numpy_ref()` 零拷贝;
  `image.Image(w, h, fmt, alloc=image.ALLOC_REF, data=np)` 零拷贝回建。
- 曝光/白平衡:嘉楠 Sensor 手册有 `sensor.auto_exposure(False)`/`sensor.exposure(us)`/
  `sensor.again()`(部分 sensor 支持,run 前/后调用时机有别);立创 FAQ 却称固件未开放
  AE/AWB 手控——**上板实测为准**;不可用时用 cv_lite 软件白平衡/曝光调整兜底。

## UART + FPIOA(对接 MSPM0)

```python
from machine import UART, FPIOA

fpioa = FPIOA()
fpioa.set_function(11, FPIOA.UART2_TXD)   # 庐山派 GH1.25 座2: UART2 = GPIO11/12(两板一致,首选)
fpioa.set_function(12, FPIOA.UART2_RXD)
u2 = UART(UART.UART2, baudrate=115200, bits=UART.EIGHTBITS,
          parity=UART.PARITY_NONE, stop=UART.STOPBITS_ONE)
u2.write("X10Y-5Z1E")
data = u2.read()          # 无数据返回 None(不是 b''!)
u2.deinit()               # 程序结束必须释放
```

硬规则:
1. **UART0 系统占用禁用**。首选 UART2(GPIO11/12,GH1.25 座丝印"2",线序 V/R/T/G)。
2. UART3 两板引脚不同:标准版 GPIO50/51,Lite 版 GPIO32/33——写代码前确认板型。
3. 任何引脚用前先 `fpioa.set_function`;`fpioa.help()` 打印全部复用表。
4. API 手册与教程对"UART3 是否可用"矛盾,保守用 UART1/2/4。
5. 无 `uart.any()`(K210/OpenMV 写法),用 `read()` 返回 None 判断。
6. IO 全 3.3V(ADC 限 1.8V);与 5V 单片机互连必须电平转换;
   板已供电时 GH1.25 的 V 脚必须悬空。

## GPIO / PWM(板载资源两板不同)

```python
from machine import Pin, PWM, FPIOA
fpioa = FPIOA()
fpioa.set_function(62, FPIOA.GPIO62)
led = Pin(62, Pin.OUT)                    # 标准版红 LED=GPIO62 低电平亮(Lite=GPIO65 高电平亮)
fpioa.set_function(43, FPIOA.PWM1)        # 标准版蜂鸣器 GPIO43→PWM1(最佳 4kHz)
beep = PWM(1); beep.freq(4000); beep.duty_u16(32768)
```

- 用户按键:标准版 GPIO53(下拉,按下=高)/Lite GPIO64。
- **PWM 分组共频**:PWM0/1/2 一组、PWM3/4/5 一组,同组频率联动——
  蜂鸣器(4kHz)与舵机(50Hz)必须分组;**舵机用 PWM3~5 组**。
- duty()/duty_u16()/duty_ns() 三选一,推荐 duty_u16。

## YOLO(kmodel,部署链详见 yolo-deployment.md)

```python
from libs.PipeLine import PipeLine
from libs.YOLO import YOLOv5              # 或 YOLOv8 / YOLO11(v8/11 还支持 obb)
from libs.Utils import *
import gc

pl = PipeLine(rgb888p_size=[640, 360], display_mode="lcd")   # lcd=ST7701 / hdmi=LT9611
pl.create()
yolo = YOLOv5(task_type="detect", mode="video", kmodel_path="/sdcard/best.kmodel",
              labels=["a", "b"], rgb888p_size=[640, 360], model_input_size=[320, 320],
              display_size=pl.get_display_size(), conf_thresh=0.5, nms_thresh=0.45,
              max_boxes_num=50, debug_mode=0)
yolo.config_preprocess()                  # 必须调用
while True:
    os.exitpoint()
    img = pl.get_frame()                  # ulab ndarray(CHW, RGBP888)
    res = yolo.run(img)                   # 检测: [框, 分数, 类别索引] 列表
    yolo.draw_result(res, pl.osd_img)
    pl.show_image()
    gc.collect()
yolo.deinit(); pl.destroy()
```

- PipeLine(YOLO 的 RGBP888 流)与 snapshot(传统视觉的 RGB565 流)是**两套路径**;
  同时要 YOLO+传统视觉,用多通道写法:chn0 YUV420SP bind 显示、chn1 RGBP888 给 AI、
  chn2 RGB565 给 find_*(通道并存的完整写法官方无直接例程,先做最小验证)。
- 检测框坐标在 rgb888p_size 坐标系,画到屏幕按显示分辨率比例换算。
- 退出总顺序(AI 程序):del ai2d → del kpu → sensor.stop() → Display.deinit()
  → sleep → MediaManager.deinit() → nn.shrink_memory_pool()。

## 与 MaixPy 高危混写点(生成代码前自检)

| 错误(MaixPy 写法) | K230 正确写法 |
|---|---|
| `from maix import camera` / `cam.read()` | `from media.sensor import *` / `sensor.snapshot()` |
| `disp.show(img)` | `Display.show_image(img)` |
| `while not app.need_exit():` | `while True: os.exitpoint()` |
| `blob[0], blob[1]` 下标 | `blob.x(), blob.y()` 方法 |
| `from maix import uart; uart.UART("/dev/ttyS1",...)` | `from machine import UART; UART(UART.UART2,...)` |
| `pinmap.set_pin_function("A19","UART1_TX")` | `fpioa.set_function(11, FPIOA.UART2_TXD)` |
| `.mud` 模型 / nn.YOLOv5(maix) | `.kmodel` / libs.YOLO(PipeLine) |
| `import cv2` | `import cv_lite`(见 k230-opencv.md) |
| 无媒体清理直接退出 | try/finally 五步清理 |

## 待核验

- FPIOA.UART1_TXD 等常量名(按 UART0_TXD 模式推定);上板 `fpioa.help()` 确认。
- 多通道(显示+AI+传统视觉三路并存)的官方支持程度。
- Lite 板 os.uname() 确切返回值。
- exposure/again API 在庐山派固件的实际可用性(嘉楠手册 vs 立创 FAQ 矛盾)。
- find_qrcodes/find_apriltags 在 K230 的帧率量级(无官方基准)。
