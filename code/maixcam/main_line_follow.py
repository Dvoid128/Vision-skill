# main_line_follow.py — 视觉巡线(仅当题目要求视觉巡迹或需要线型语义时用;
# 常规巡线优先灰度阵列给 MSPM0,见 references/vision-archetypes.md §1)
# 原生 find_blobs 路线(比 cv2 快),灰度相机再提速。

from maix import camera, display, image, app, time
from line_roi import LineFollower
from uart_link import UartLink

# ========== CONFIG ==========
W, H = 320, 240
TH_BLACK = [[0, 40, -30, 30, -30, 30]]   # LAB 黑线(白底)经验初值,现场标定
SEND_HZ = 50
EVENT_CODE = {"": 1, "coast": 1, "cross?": 4, "stop_line": 3, "lost": 0}
# ============================

cam = camera.Camera(W, H)                # 需要更高帧率:image.Format.FMT_GRAYSCALE,阈值改 [[0,40]]
cam.skip_frames(20)
disp = display.Display()
link = UartLink(115200, send_hz=SEND_HZ)
link.ready()
lf = LineFollower(W, H)
img_cur = None
fps_t, fps_n = time.ticks_ms(), 0


def band_center(roi):
    bs = img_cur.find_blobs(TH_BLACK, roi=roi, pixels_threshold=50, merge=True)
    if not bs:
        return None
    b = max(bs, key=lambda x: x[2] * x[3])
    return (b[0] + b[2] / 2.0, b[2] / float(roi[2]))   # (线中心x, 线宽占带宽比)


while not app.need_exit():
    img_cur = cam.read()
    r = lf.step(band_center)

    z = EVENT_CODE.get(r["event"], 1)
    if r["state"] == 3:          # S_STOP
        z = 3
    elif r["state"] == 1:        # S_LOST
        z = 0
    # X=横向误差(右正) A=线角x10 Z=事件
    link.send(r["err"], 0, z, extra="A%d" % int(r["angle_deg"] * 10))

    # 可视化
    for (x, y, w, h) in lf.bands:
        img_cur.draw_rect(x, y, w, h, image.COLOR_BLUE)
    img_cur.draw_string(4, 4, "e:%d a:%.1f %s" % (int(r["err"]), r["angle_deg"], r["event"]),
                        image.COLOR_RED)
    now = time.ticks_ms()
    fps_n += 1
    if now - fps_t >= 1000:
        print("fps", fps_n, r)
        fps_t, fps_n = now, 0
    disp.show(img_cur)
