# main_yolo_detect.py — 庐山派 K230 YOLO 检测完整流水线(2025H 型语义识别)
# kmodel 来源:嘉楠云平台在线训练(最快)或 nncase 2.9.0 本地转换,
# 链路见 references/yolo-deployment.md。检测结果同样过状态机再上报。

import time, os, gc
from libs.PipeLine import PipeLine
from libs.YOLO import YOLOv5              # 训练用的是 v8/11 就换类名
from libs.Utils import *
from tracker import TargetTracker
from uart_link import UartLink

# ========== CONFIG ==========
KMODEL = "/sdcard/best.kmodel"
LABELS = ["target_a", "target_b"]         # 与训练 data.yaml 顺序完全一致!
MODEL_INPUT = [320, 320]                  # 与转换时 input_width/height 一致
RGB888P_SIZE = [640, 360]                 # 推理帧分辨率
DISPLAY_MODE = "lcd"                      # lcd=ST7701 / hdmi=LT9611;无屏调试也可跑
CONF, NMS = 0.5, 0.45
WANT_CLASS = 0                            # 只上报这个类别(多类别按题扩展)
SEND_HZ = 30
# ============================

pl = None
yolo = None
link = None
try:
    pl = PipeLine(rgb888p_size=RGB888P_SIZE, display_mode=DISPLAY_MODE)
    pl.create()
    yolo = YOLOv5(task_type="detect", mode="video", kmodel_path=KMODEL, labels=LABELS,
                  rgb888p_size=RGB888P_SIZE, model_input_size=MODEL_INPUT,
                  display_size=pl.get_display_size(), conf_thresh=CONF,
                  nms_thresh=NMS, max_boxes_num=50, debug_mode=0)
    yolo.config_preprocess()

    link = UartLink(115200, send_hz=SEND_HZ)
    link.ready()
    cx0, cy0 = RGB888P_SIZE[0] // 2, RGB888P_SIZE[1] // 2
    trk = TargetTracker(confirm_n=3, lost_n=6, max_jump=150, roi_pad=0,
                        frame_w=RGB888P_SIZE[0], frame_h=RGB888P_SIZE[1])

    while True:
        os.exitpoint()
        img = pl.get_frame()
        res = yolo.run(img)

        # 取指定类别中置信度最高的框(res 为 [框, 分数, 类别] 结构,详见 YOLO 模块手册)
        det = None
        best_score = 0
        if res:
            for box in res:
                # libs.YOLO 检测返回:box = [x, y, w, h, score, class_id](以固件实际为准,
                # 首次运行 print(res) 核对字段顺序后按需调整此处解析)
                try:
                    x, y, w, h, score, cid = box[0], box[1], box[2], box[3], box[4], int(box[5])
                except (IndexError, TypeError):
                    break
                if cid == WANT_CLASS and score > best_score:
                    det = (x + w / 2.0, y + h / 2.0, w, h)
                    best_score = score

        locked, tx, ty = trk.feed(det)
        if locked:
            link.send(tx - cx0, cy0 - ty, 1, extra="N%d" % WANT_CLASS)
        else:
            link.send(0, 0, 0)

        yolo.draw_result(res, pl.osd_img)
        pl.show_image()
        gc.collect()

except KeyboardInterrupt:
    pass
finally:
    if yolo:
        yolo.deinit()
    if pl:
        pl.destroy()
    if link:
        link.deinit()
