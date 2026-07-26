# main_aim_gimbal.py — 云台激光打靶完整流水线(2025E / 2023E / 2026吉D 型)
# MaixCAM / MaixCAM Pro / MaixCAM2 通用。
# 链路:相机(锁曝光) → 靶检测(黑框矩形→单应→靶心) → 状态机+ROI跟随
#       → 卡尔曼(延迟补偿) → PID双轴舵机 → 串口上报 MSPM0
# 部署:与 algorithms/ 四个文件同目录放板上,MaixVision 运行完整项目。

from maix import camera, display, image, app, time, pwm, pinmap, err
import cv2
import numpy as np
from kalman import AlphaBeta
from pid import PID, ServoGimbal
from tracker import TargetTracker
from geometry import order_points, quad_valid, homography_from_4pts, invert_h, apply_h
from uart_link import UartLink

# ========== CONFIG(现场只动这一区)==========
W, H = 320, 240                    # 打靶题分辨率纪律:320 够用,帧率优先
CENTER_X, CENTER_Y = W // 2, H // 2
LASER_OFF_X, LASER_OFF_Y = 0, 0    # 激光与光轴的像素静差:近距打点标定后填(关键!)
TARGET_W_CM, TARGET_H_CM = 21.0, 29.7   # 靶框物理尺寸(2026吉D 半A4 竖放约 21.0x14.85 自行按题改)
GRAY_MAX = 60                      # 黑框二值化上限(白底黑胶带经验 40~80,现场标)
MIN_AREA, MAX_AREA = 300, 40000
PREDICT_LAG = 0.06                 # 端到端延迟秒,按 debugging-playbook 实测后填
SERVO_X_PWM, SERVO_X_PIN = 7, "A19"   # 舵机引脚按接线改;A19 与 UART1_TX 冲突时换引脚!
SERVO_Y_PWM, SERVO_Y_PIN = 6, "A18"   # (默认串口走 UART1 时,舵机务必用其他引脚,此处仅示例)
FEATURE_SEND = True                # 得分功能开关
FEATURE_GIMBAL = True
# ============================================

cam = camera.Camera(W, H)
cam.skip_frames(30)
# 锁曝光+白平衡:阈值不随光照漂移(打靶题必做;数值现场自动值附近微调)
cam.exp_mode(camera.AeMode.Manual) if hasattr(camera, "AeMode") else None
disp = display.Display()
link = UartLink(115200, send_hz=50)
link.ready()

def make_servo(pwm_id, pin):
    err.check_raise(pinmap.set_pin_function(pin, "PWM%d" % pwm_id), "pwm pin failed")
    p = pwm.PWM(pwm_id, freq=50, duty=7.5, enable=True)
    return lambda duty: p.duty(duty)

gimbal = None
if FEATURE_GIMBAL:
    gimbal = ServoGimbal(make_servo(SERVO_X_PWM, SERVO_X_PIN),
                         make_servo(SERVO_Y_PWM, SERVO_Y_PIN),
                         pid_x=PID(0.08, 0.002, 0.02, out_limit=2.0, deadband=2.0),
                         pid_y=PID(0.08, 0.002, 0.02, out_limit=2.0, deadband=2.0))

trk = TargetTracker(confirm_n=3, lost_n=5, max_jump=80, roi_pad=40, frame_w=W, frame_h=H)
kf = AlphaBeta(0.5)
t_prev = time.ticks_ms()
fps_t, fps_n = time.ticks_ms(), 0


def detect_target(img_np, roi):
    """ROI 内找黑胶带矩形框,返回 (靶心px, 角点) 或 None。
    用单应把'靶框角点'映射出'靶心',比直接找红点稳(红点太小/反光丢失时靶心仍在)。"""
    x0, y0, rw, rh = roi
    view = img_np[y0:y0 + rh, x0:x0 + rw]
    gray = cv2.cvtColor(view, cv2.COLOR_BGR2GRAY)
    mask = cv2.inRange(gray, 0, GRAY_MAX)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best, best_area = None, MIN_AREA
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if not (best_area < area < MAX_AREA):
            continue
        approx = cv2.approxPolyDP(cnt, 0.03 * cv2.arcLength(cnt, True), True)
        if len(approx) != 4:
            continue
        pts = [(int(p[0][0]) + x0, int(p[0][1]) + y0) for p in approx]
        pts = order_points(pts)
        if not quad_valid(pts, min_edge=12, angle_tol=35):
            continue
        best, best_area = pts, area
    if best is None:
        return None
    Hm = homography_from_4pts(best, [(0, 0), (TARGET_W_CM, 0),
                                     (TARGET_W_CM, TARGET_H_CM), (0, TARGET_H_CM)])
    if Hm is None:
        return None
    Hi = invert_h(Hm)
    bx, by = apply_h(Hi, TARGET_W_CM / 2, TARGET_H_CM / 2)   # 靶心=物理中心映回像素
    w = max(p[0] for p in best) - min(p[0] for p in best)
    h = max(p[1] for p in best) - min(p[1] for p in best)
    return (bx, by, w, h), best


while not app.need_exit():
    img = cam.read()
    img_np = image.image2cv(img)
    now = time.ticks_ms()
    dt = max(1, now - t_prev) / 1000.0
    t_prev = now

    det = detect_target(img_np, trk.roi())
    corners = None
    if det:
        (bx, by, w, h), corners = det
        locked, cx, cy = trk.feed((bx, by, w, h))
    else:
        locked, cx, cy = trk.feed(None)

    if locked:
        x, y = kf.update(cx, cy, dt) if det else kf.coast(dt)
        aim_x, aim_y = kf.predict_ahead(PREDICT_LAG)          # 打提前量
        aim_x += LASER_OFF_X                                  # 激光静差补偿
        aim_y += LASER_OFF_Y
        if FEATURE_GIMBAL:
            gimbal.track(aim_x, aim_y, CENTER_X, CENTER_Y, dt)
        if FEATURE_SEND:
            link.send(aim_x - CENTER_X, CENTER_Y - aim_y, 1)  # y 翻转为"上正"
        cv2.circle(img_np, (int(aim_x), int(aim_y)), 4, (0, 0, 255), -1)
        if corners:
            cv2.polylines(img_np, [np.array(corners, dtype=np.int32)], True, (0, 255, 0), 2)
    else:
        kf.reset()
        if FEATURE_GIMBAL:
            gimbal.hold()
        if FEATURE_SEND:
            link.send(0, 0, 0)                                # 丢失帧=心跳

    # 下位机指令(可选):M1 开始 / M0 待机 等
    for pre, val in link.poll():
        pass

    fps_n += 1
    if now - fps_t >= 1000:
        cv2.putText(img_np, "fps:%d st:%d" % (fps_n, trk.state), (4, 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1)
        print("fps", fps_n, "state", trk.state)
        fps_t, fps_n = now, 0
    disp.show(image.cv2image(img_np))
