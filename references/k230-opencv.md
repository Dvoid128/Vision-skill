# K230 的"OpenCV":cv_lite 加速模块(主力工具)

团队策略:K230 上传统视觉**优先走 cv_lite**。它是嘉楠官方在底层用 OpenCV/C++
实现的加速模块——**不是完整 opencv,K230 CanMV 不能 `import cv2`**;
但它把电赛最常用的任务做成了高性能积木,速度大幅超过 OpenMV 式 image 模块。

固件前提:cv_lite 需 daily_build 固件(官方注明);庐山派用对应 LCKFB 固件,
上板先 `import cv_lite` 验证。板端例程:`/sdcard/examples/23-CV_Lite/`。

## 为什么是主力(官方性能对比,480x640)

| 任务 | cv_lite | OpenMV式image | 加速比 |
|---|---|---|---|
| 找圆(霍夫) | **24fps** | 1.2fps | 20× |
| 找矩形 | **38-40fps** | 4.6-8fps | 5-8× |
| 灰度色块 | 90fps | 57fps | 1.6× |
| 彩色色块 | 80fps | 44fps | 1.8× |
| Canny 边缘 | 53-57fps | 11fps | 5× |

结论:**找圆(激光斑/靶环/钢球)和找矩形(靶纸/黑框)必用 cv_lite**——
image 模块的 1.2fps 霍夫圆在闭环控制里不可用。简单色块两者都够;
需要 Blob 对象方法(rotation/elongation)或 LAB 阈值生态时用 image.find_blobs。

## 数据流转(零拷贝三件套)

```python
img = sensor.snapshot()               # 格式必须与 API 匹配:grayscale_* 要灰度,rgb888_* 要 RGB888
img_np = img.to_numpy_ref()           # 共享内存取 ulab ndarray
# cv_lite.xxx(image_shape, img_np, ...)
out = image.Image(w, h, image.GRAYSCALE, alloc=image.ALLOC_REF, data=np_data)  # 回建
```

**image_shape 统一 [高, 宽]**(如 [480,640]),与 image.Image(w,h) 相反——最高频笔误。
Sensor 出图格式配错(如 RGB565 喂 rgb888_* API)直接出错。

## API 速查(全部 32 个,按用途)

### 检测(返回扁平 int 列表,无对象方法,cx=x+w//2 自算)

```python
import cv_lite
shape = [480, 640]                                    # [H, W]

# 色块:灰度版阈值 [min,max];RGB888 版阈值 [R_min,R_max,G_min,G_max,B_min,B_max](RGB空间,非LAB!)
blobs = cv_lite.grayscale_find_blobs(shape, np_img, 230, 255, min_area, kernel_size)
blobs = cv_lite.rgb888_find_blobs(shape, np_img, [120,255,0,50,0,50], 100, 1)
# 返回 [x,y,w,h, x,y,w,h, ...] 每4个一组

# 圆(HoughCircles 语义):返回 [x,y,r, ...] 每3个一组
circles = cv_lite.grayscale_find_circles(shape, np_img, dp=1, minDist=20,
                                         param1=80, param2=20, minRadius=10, maxRadius=50)
# rgb888_find_circles 同参

# 矩形(Canny+approxPolyDP 思路):返回 [x,y,w,h, ...]
rects = cv_lite.grayscale_find_rectangles(shape, np_img,
        50, 150,      # canny 低/高阈值
        0.04,         # approx_epsilon 拟合精度
        0.001,        # 最小面积占比
        0.3,          # max_angle_cos(越小越接近直角;rgb888 版官方示例用 0.5)
        5)            # 高斯核(奇数)
# *_with_corners 版每项 12 数:[x,y,w,h, c1x,c1y,c2x,c2y,c3x,c3y,c4x,c4y] —— 靶纸角点直接可用

# 角点(Shi-Tomasi):返回 [x0,y0,x1,y1,...]
corners = cv_lite.rgb888_find_corners(shape, np_img, max_corners=20,
                                      quality_level=0.01, min_distance=20.0)
# 边缘图:grayscale_find_edges / rgb888_find_edges(返回 ndarray)
```

### 预处理(光照对抗武器库)

- 二值化:`grayscale/rgb888_threshold_binary`
- 形态学(rgb888):`erode / dilate / open / close / tophat / blackhat / gradient`
- 滤波:`rgb888_mean_blur / gaussian_blur`
- **软件白平衡**:`rgb888_white_balance_gray_world_fast(_ex)` / `white_patch(_ex)`(47/22fps)
- **软件曝光调整**:`rgb888_adjust_exposure(_fast)`(65fps)
- 直方图:`rgb888_calc_histogram`

赛场光照不可控 + K230 硬件 AE/AWB 手控存疑 → **先灰度世界白平衡再做颜色分割**,
可显著减少阈值漂移,这是 K230 独有的软件兜底方案。

### 标定与测距(2025C 单目测量同款能力)

```python
# 去畸变(内参9元素扁平: fx,0,cx, 0,fy,cy, 0,0,1;畸变5系数;PC端 cv2.calibrateCamera 标定)
out_np = cv_lite.rgb888_undistort(shape, np_img, camera_matrix, dist_coeffs, len(dist_coeffs))
# 变体:rgb888_undistort_fast / rgb888_undistort_new_cam_mat

# 已知 ROI 实际尺寸(cm)→ PnP 解距离(cm)
d = cv_lite.rgb888_pnp_distance(shape, np_img, [x,y,w,h], camera_matrix,
                                dist_coeffs, len(dist_coeffs), roi_w_cm, roi_h_cm)

# 一条龙:去畸变+边缘+最大矩形+四角点+PnP
# 返回 [distance, [x,y,w,h], [[x1,y1],[x2,y2],[x3,y3],[x4,y4]]];distance<=0 表示没找到
res = cv_lite.rgb888_pnp_distance_from_corners(shape, np_img, camera_matrix,
                                               dist_coeffs, len(dist_coeffs),
                                               obj_w_cm, obj_h_cm)
```

`rgb888_pnp_distance_from_corners` 就是"A4 黑框测距"(2025C/2020G 原型)的现成解:
A4 黑胶带框已知尺寸 → 一次调用得距离+角点。多矩形场景的选择策略官方未说明(待核验)。

## 最小示例(RGB888 找矩形,可直接跑)

```python
import time, os, gc
from media.sensor import *
from media.display import *
from media.media import *
import cv_lite

W, H = 640, 480
sensor = None
try:
    sensor = Sensor(id=2, width=W, height=H)
    sensor.reset()
    sensor.set_framesize(width=W, height=H)
    sensor.set_pixformat(Sensor.RGB888)               # rgb888_* 系必须 RGB888
    Display.init(Display.VIRT, width=W, height=H, fps=60)
    MediaManager.init()
    sensor.run()
    shape = [H, W]
    while True:
        os.exitpoint()
        img = sensor.snapshot()
        np_img = img.to_numpy_ref()
        rects = cv_lite.rgb888_find_rectangles(shape, np_img, 50, 150, 0.04, 0.001, 0.5, 5)
        for i in range(0, len(rects), 4):
            x, y, w, h = rects[i:i+4]
            img.draw_rectangle(x, y, w, h, color=(255, 0, 0), thickness=2)
        Display.show_image(img)
        gc.collect()
finally:
    if isinstance(sensor, Sensor):
        sensor.stop()
    Display.deinit()
    os.exitpoint(os.EXITPOINT_ENABLE_SLEEP)
    time.sleep_ms(100)
    MediaManager.deinit()
```

(画图 API 支持 RGB888;但 image 的 find_* 系不支持 RGB888——两套别混。)

## ulab.numpy 的边界

CanMV 内置 ulab(numpy 子集):切片/算术/统计/FFT/基础 linalg——用于多帧滑窗滤波、
坐标变换、直方图后处理。**没有** solvePnP/findHomography 等 OpenCV 高级函数,
这些只有 cv_lite 已封装项;更复杂的几何在 PC 端预计算或换算成解析式。

## 待核验

1. cv_lite 是否已进 PreRelease/正式固件;庐山派 LCKFB 固件是否同步——上板 import 验证。
2. rgb888_find_blobs 阈值顺序推定 [R_min,R_max,G_min,G_max,B_min,B_max](示例
   [120,255,0,50,0,50] 检红色与之一致),纯色卡实测确认。
3. 320x240 下各 API 帧率(官方只给 480x640;更小图应更快,实测)。
4. 无灰度版形态学/滤波——灰度需要时用 image 模块的 erode/dilate 代替。
