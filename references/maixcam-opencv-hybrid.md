# MaixCAM 系板端 OpenCV 混合写法(image2cv / cv2)

MaixCAM/Pro/2 跑 Linux,板端可直接 `import cv2`(与 numpy)。本队 25 年 E 题
即用此路线跑通矩形检测。**默认策略:原生 MaixPy API 优先(更快),cv2 只在
原生做不到时上**——这是团队确认的取舍,不是参考仓库那种一刀切禁用。

## 何时用 cv2(白名单)

原生 API 没有对应能力的场景:
- `cv2.approxPolyDP` 四边形拟合 + 角点排序(任意姿态矩形/靶纸,原生 find_rects 鲁棒性不足时)
- `cv2.adaptiveThreshold` 自适应二值化(光照不均场地)
- `cv2.findContours` + 轮廓几何过滤(面积/长宽比/角度的精细筛选)
- `cv2.solvePnP` / `cv2.findHomography` / `cv2.getPerspectiveTransform`(单目测量、透视校正)
- `cv2.HoughCircles`(靶环/钢球,原生 find_circles 不满足时)
- `cv2.calibrateCamera`(PC 端标定,板端只用内参结果)

反例(禁止,原生更快):色块检测用 cv2.inRange 全图扫——用 `img.find_blobs`;
巡线用 cv2——用 `img.get_regression`;画框写字用 cv2.putText——用 `img.draw_*`。

## 标准转换模式(本队 25 年 E 题验证过的骨架)

```python
from maix import camera, display, image, app
import cv2
import numpy as np

cam = camera.Camera(320, 240)            # cv2 路线分辨率压到 320x240,CPU 吃不动大图
disp = display.Display()

while not app.need_exit():
    img = cam.read()
    img_np = image.image2cv(img)         # maix.image.Image -> numpy(BGR),官方转换函数
    gray = cv2.cvtColor(img_np, cv2.COLOR_BGR2GRAY)
    mask = cv2.inRange(gray, 0, 60)      # 或 adaptiveThreshold(慢一档但抗光照不均)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if not (MIN_AREA < area < MAX_AREA):
            continue
        approx = cv2.approxPolyDP(cnt, 0.03 * cv2.arcLength(cnt, True), True)
        if len(approx) != 4:
            continue
        # ... 角点排序 order_points / 角度校验 / 长宽比打分 ...
    disp.show(image.cv2image(img_np))    # numpy -> maix Image 回显
```

要点:
1. `image.image2cv()` / `image.cv2image()` 是官方转换对;转换本身有拷贝开销,
   每帧只转一次,处理管线全在 numpy 域完成再转回。
2. cv2 域颜色是 **BGR**(不是 RGB),cv2.cvtColor 的 code 按 BGR 写。
3. 分辨率纪律:cv2 路线 320x240 起步;640x480 的 findContours+approxPolyDP
   在 SG2002 单核上帧率显著下降(具体数字按板实测,MaixCAM2 双核 A53 余量更大)。
4. 阈值二选一策略(25年E题实战经验):固定 inRange 快、适合慢速移动;
   adaptiveThreshold 抗光照/快速移动但降帧率——做成可切换配置,现场按光照选。

## 混合管线的推荐分工

```
cam.read() ──> 原生 find_blobs/get_regression(粗定位,快) ──> ROI
                                            │
                    ROI 内 image2cv ──> cv2 精细几何(拟合/PnP) ──> 结果
```

先用原生 API 在全图找候选 ROI,只对 ROI 做 cv2 精细处理——比全图 cv2 快数倍。
ROI 裁剪用 `img.crop(x,y,w,h)` 后再转 cv2,或转 cv2 后 numpy 切片(后者零拷贝)。

## 性能预算纪律

- 主循环帧率必须实测打印(`maix.time.fps()` 或自计时),写进验收记录;
  "上位机预览流畅"不代表板端帧率达标。
- cv2 路线帧率 < 控制环需求时的降级顺序:降分辨率 → 缩 ROI → 降处理频率
  (隔帧处理+插值输出)→ 换原生 API 粗方案。
- 禁止在主循环里每帧 `np.zeros`/大数组分配——预分配缓冲区复用。

## PC 端 OpenCV 的用法(开发流程)

1. **算法预验证**:用手机拍场地照片/视频,PC 上 cv2 跑通算法与阈值范围,再移植上板
   (PC 与板端 cv2 API 一致,移植成本低——这是 cv2 路线独有的开发效率优势)。
2. **相机标定**:棋盘格 `cv2.calibrateCamera` 在 PC 完成,内参/畸变系数抄进板端代码。
3. **数据集处理**:YOLO 训练前的裁剪/增广脚本。
4. PC 验证过的阈值上板必须重调(传感器/ISP 不同),只可当初值。

## K230 注意

庐山派 CanMV **没有 cv2**,本文件写法不适用;K230 的等价能力走 cv_lite
(见 `k230-opencv.md`)。给 K230 生成代码时出现 `import cv2` 即为错误。
