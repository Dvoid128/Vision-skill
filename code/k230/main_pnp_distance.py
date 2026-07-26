# main_pnp_distance.py — 庐山派 K230 单目测距(2025C / 2020G 型)
# cv_lite 一条龙:去畸变+最大矩形+角点+PnP → 距离(cm)。
# 前置:PC 端 cv2.calibrateCamera 棋盘格标定,把内参/畸变抄进 CONFIG。
# 一键测量模式:收到 MSPM0 的 M1 指令(或按键)→ 连拍 N 帧取中值 → 回报 D 值。

import time, os, gc
from media.sensor import *
from media.display import *
from media.media import *
import cv_lite
from uart_link import UartLink

# ========== CONFIG ==========
W, H = 640, 480
SHAPE = [H, W]
# 相机内参(棋盘格标定结果,示例值必须替换!)
CAMERA_MATRIX = [789.12, 0.0, 308.82,
                 0.0, 784.64, 220.81,
                 0.0, 0.0, 1.0]
DIST_COEFFS = [-0.0033, -0.0100, -0.0130, -0.0081, -1.0638]
OBJ_W_CM, OBJ_H_CM = 21.0, 29.7      # A4 黑框外沿(2025C 按题面:边框线宽2cm,注意量哪条沿)
N_SAMPLES = 7                        # 一键测量取样帧数,取中值抗离群
CONTINUOUS = True                    # True=连续测量显示;False=等 M1 指令触发
# ============================

sensor = None
link = None

def measure_once(img):
    np_img = img.to_numpy_ref()
    res = cv_lite.rgb888_pnp_distance_from_corners(
        SHAPE, np_img, CAMERA_MATRIX, DIST_COEFFS, len(DIST_COEFFS),
        OBJ_W_CM, OBJ_H_CM)
    d, rect, corners = res[0], res[1], res[2]
    return (d, rect, corners) if d > 0 else (None, None, None)

try:
    sensor = Sensor(id=2, width=W, height=H)
    sensor.reset()
    sensor.set_framesize(width=W, height=H)
    sensor.set_pixformat(Sensor.RGB888)
    Display.init(Display.VIRT, width=W, height=H, fps=60)
    MediaManager.init()
    sensor.run()
    link = UartLink(115200, send_hz=20)
    link.ready()

    pending = CONTINUOUS
    while True:
        os.exitpoint()
        img = sensor.snapshot()

        for pre, val in link.poll():
            if pre == "M" and val == 1:
                pending = True                    # 一键测量触发

        if pending:
            if CONTINUOUS:
                d, rect, corners = measure_once(img)
                if d:
                    link.send(0, 0, 1, extra="D%d" % int(d * 10))   # D 单位 0.1cm
                    img.draw_rectangle(rect[0], rect[1], rect[2], rect[3],
                                       color=(255, 0, 0), thickness=2)
                    img.draw_string_advanced(10, 10, 32, "D=%.1fcm" % d, color=(0, 255, 0))
                else:
                    link.send(0, 0, 0)
                    img.draw_string_advanced(10, 10, 32, "NO TARGET", color=(255, 0, 0))
            else:
                # 触发式:连拍取中值(5s 限时题在此模式下约 1~2s 完成)
                samples = []
                for _ in range(N_SAMPLES):
                    os.exitpoint()
                    im = sensor.snapshot()
                    d, _, _ = measure_once(im)
                    if d:
                        samples.append(d)
                if samples:
                    samples.sort()
                    d = samples[len(samples) // 2]
                    link.send_event(6)                            # 6=完成
                    link.serial.write("X0Y0Z1D%dE" % int(d * 10))
                    print("D = %.1f cm (n=%d)" % (d, len(samples)))
                else:
                    link.send_event(0)
                pending = False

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
