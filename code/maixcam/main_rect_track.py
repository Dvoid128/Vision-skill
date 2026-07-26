# main_rect_track.py — 矩形目标跟踪(本队 25E 代码的升级版)
# 相比原版三处提效(实测方向,数值上板验证):
#   1. ROI 跟随:锁定后只在目标邻域检测 → findContours 输入面积降 5~10 倍
#   2. 状态机+卡尔曼:单帧丢检不再输出 "No Rect",coast 顶帧,串口输出连续
#   3. 固定周期发送+丢失心跳:MSPM0 可判视觉活着,控制不抖
# 保留原版的双阈值策略(固定 inRange / adaptiveThreshold 可切换)。

from maix import camera, display, image, app, time
import cv2
import numpy as np
from kalman import AlphaBeta
from tracker import TargetTracker
from geometry import order_points, quad_valid
from uart_link import UartLink

# ========== CONFIG ==========
W, H = 320, 240
CENTER_X, CENTER_Y = 160, 120
OFFSET_X, OFFSET_Y = 13, 24        # 沿用原版机械安装偏移
THRESH_MIN, THRESH_MAX = 0, 60
ADAPTIVE = False                   # True=自适应二值化(抗光照不均/快速移动,降帧率)
MIN_AREA, MAX_AREA = 20, 5000
IDEAL_RATIO = 1.5                  # 目标长宽比
SEND_HZ = 50
# ============================

cam = camera.Camera(W, H)
cam.skip_frames(20)
disp = display.Display()
link = UartLink(115200, send_hz=SEND_HZ)
link.ready()
trk = TargetTracker(confirm_n=2, lost_n=5, max_jump=100, roi_pad=30, frame_w=W, frame_h=H)
kf = AlphaBeta(0.5)
t_prev = time.ticks_ms()
fps_t, fps_n = t_prev, 0


def find_rect(img_np, roi):
    x0, y0, rw, rh = roi
    gray = cv2.cvtColor(img_np[y0:y0 + rh, x0:x0 + rw], cv2.COLOR_BGR2GRAY)
    if ADAPTIVE:
        mask = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                     cv2.THRESH_BINARY_INV, 31, 5)
    else:
        mask = cv2.inRange(gray, THRESH_MIN, THRESH_MAX)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best, best_score = None, -1
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if not (MIN_AREA < area < MAX_AREA):
            continue
        approx = cv2.approxPolyDP(cnt, 0.03 * cv2.arcLength(cnt, True), True)
        if len(approx) != 4:
            continue
        pts = [(int(p[0][0]) + x0, int(p[0][1]) + y0) for p in approx]
        pts = order_points(pts)
        if not quad_valid(pts, min_edge=12, angle_tol=35):
            continue
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if h == 0 or w <= h:
            continue
        score = max(0, 100 - abs(w / h - IDEAL_RATIO) / IDEAL_RATIO * 100)
        if score > best_score:
            best_score, best = score, (pts, w, h)
    return best


while not app.need_exit():
    img = cam.read()
    img_np = image.image2cv(img)
    now = time.ticks_ms()
    dt = max(1, now - t_prev) / 1000.0
    t_prev = now

    r = find_rect(img_np, trk.roi())
    if r:
        pts, w, h = r
        cx = sum(p[0] for p in pts) / 4.0
        cy = sum(p[1] for p in pts) / 4.0
        locked, tx, ty = trk.feed((cx, cy, w, h))
        cv2.polylines(img_np, [np.array(pts, dtype=np.int32)], True, (0, 255, 0), 2)
    else:
        locked, tx, ty = trk.feed(None)

    if locked:
        x, y = kf.update(tx, ty, dt) if r else kf.coast(dt)
        err_x = int(x - CENTER_X + OFFSET_X)
        err_y = int(CENTER_Y - y + OFFSET_Y)
        link.send(err_x, err_y, 1)
        cv2.circle(img_np, (int(x), int(y)), 3, (0, 0, 255), -1)
        cv2.putText(img_np, "X:%d Y:%d" % (err_x, err_y), (4, 32),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    else:
        kf.reset()
        link.send(0, 0, 0)
        cv2.putText(img_np, "SEARCH", (4, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)

    fps_n += 1
    if now - fps_t >= 1000:
        print("fps", fps_n, "state", trk.state, "roi", trk.roi())
        fps_t, fps_n = now, 0
    disp.show(image.cv2image(img_np))
