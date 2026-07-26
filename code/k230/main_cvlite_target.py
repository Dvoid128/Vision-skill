# main_cvlite_target.py — 庐山派 K230 目标检测完整流水线(cv_lite 主力路线)
# 矩形靶(黑框)/ 圆目标(激光斑/钢球)二选一,CONFIG 切换。
# 链路:Sensor(RGB888) → cv_lite 检测(比 OpenMV 式快 5~20 倍) → 状态机+ROI跟随
#       → 卡尔曼 → UART2 上报 MSPM0。
# 固件:需含 cv_lite 的 LCKFB daily_build;部署:/sdcard/main.py + algorithms 同目录。

import time, os, gc
from media.sensor import *
from media.display import *
from media.media import *
import cv_lite
from kalman import AlphaBeta
from tracker import TargetTracker
from uart_link import UartLink

# ========== CONFIG(现场只动这一区)==========
W, H = 640, 480
SHAPE = [H, W]                       # cv_lite 统一 [高,宽]!
CENTER_X, CENTER_Y = W // 2, H // 2
MODE = "rect"                        # "rect"=黑框靶 | "circle"=激光斑/钢球
# rect 参数(Canny+拟合,白底黑框经验初值)
CANNY1, CANNY2 = 50, 150
APPROX_EPS, AREA_MIN_RATIO, MAX_ANGLE_COS, BLUR = 0.04, 0.001, 0.5, 5
# circle 参数(霍夫;钢球:半径按安装高度估;激光斑:先降曝光/用灰度高阈值)
DP, MIN_DIST, PARAM1, PARAM2, R_MIN, R_MAX = 1, 30, 80, 20, 8, 60
USE_SOFT_WB = True                   # K230 硬件白平衡手控存疑 → cv_lite 软件白平衡兜底
PREDICT_LAG = 0.05                   # 端到端延迟秒,实测后填
SEND_HZ = 50
# ============================================

sensor = None
link = None
try:
    sensor = Sensor(id=2, width=W, height=H)      # 庐山派默认摄像头 CSI2
    sensor.reset()
    sensor.set_framesize(width=W, height=H)
    sensor.set_pixformat(Sensor.RGB888)           # cv_lite rgb888 系要求
    Display.init(Display.VIRT, width=W, height=H, fps=60)   # 有屏改 ST7701
    MediaManager.init()
    sensor.run()

    link = UartLink(115200, send_hz=SEND_HZ)
    link.ready()
    trk = TargetTracker(confirm_n=3, lost_n=5, max_jump=120, roi_pad=60,
                        frame_w=W, frame_h=H)
    kf = AlphaBeta(0.5)
    clock = time.clock()
    t_prev = time.ticks_ms()

    while True:
        os.exitpoint()
        clock.tick()
        img = sensor.snapshot()
        np_img = img.to_numpy_ref()
        now = time.ticks_ms()
        dt = max(1, time.ticks_diff(now, t_prev)) / 1000.0
        t_prev = now

        if USE_SOFT_WB:
            cv_lite.rgb888_white_balance_gray_world_fast(SHAPE, np_img)

        det = None
        if MODE == "rect":
            rects = cv_lite.rgb888_find_rectangles(
                SHAPE, np_img, CANNY1, CANNY2, APPROX_EPS,
                AREA_MIN_RATIO, MAX_ANGLE_COS, BLUR)
            # 选最大;需要离上帧近可加 tracker 距离项
            best, best_a = None, 0
            for i in range(0, len(rects), 4):
                x, y, w, h = rects[i:i + 4]
                if w * h > best_a:
                    best, best_a = (x, y, w, h), w * h
            if best:
                x, y, w, h = best
                det = (x + w / 2.0, y + h / 2.0, w, h)
                img.draw_rectangle(x, y, w, h, color=(0, 255, 0), thickness=2)
        else:  # circle
            cs = cv_lite.rgb888_find_circles(SHAPE, np_img, DP, MIN_DIST,
                                             PARAM1, PARAM2, R_MIN, R_MAX)
            best, best_r = None, 0
            for i in range(0, len(cs), 3):
                x, y, r = cs[i:i + 3]
                if r > best_r:
                    best, best_r = (x, y, r), r
            if best:
                x, y, r = best
                det = (float(x), float(y), 2 * r, 2 * r)
                img.draw_circle(x, y, r, color=(0, 255, 0), thickness=2)

        locked, cx, cy = trk.feed(det)
        if locked:
            fx, fy = kf.update(cx, cy, dt) if det else kf.coast(dt)
            ax, ay = kf.predict_ahead(PREDICT_LAG)
            link.send(ax - CENTER_X, CENTER_Y - ay, 1)      # 上正
            img.draw_cross(int(fx), int(fy), color=(255, 0, 0), size=8, thickness=2)
        else:
            kf.reset()
            link.send(0, 0, 0)

        img.draw_string_advanced(4, 4, 20, "fps:%.0f st:%d" % (clock.fps(), trk.state),
                                 color=(255, 255, 0))
        Display.show_image(img)
        gc.collect()

except KeyboardInterrupt:
    pass
finally:
    if isinstance(sensor, Sensor):
        sensor.stop()
    Display.deinit()
    if link:
        link.deinit()
    os.exitpoint(os.EXITPOINT_ENABLE_SLEEP)
    time.sleep_ms(100)
    MediaManager.deinit()
