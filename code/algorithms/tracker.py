# tracker.py — 目标状态机 + ROI 跟随(纯 Python,平台无关)
#
# 解决两个电赛刚需:
#   1. 单帧误检不许触发动作(所有真题的隐含要求)→ 候选/确认/丢失状态机
#   2. 帧率不够 → ROI 跟随:锁定后只在目标附近小窗口检测,检测耗时降 3~10 倍
#      (find_blobs/cv_lite/cv2 都支持 roi 参数,这是最便宜的提速手段)

S_SEARCH, S_CANDIDATE, S_TRACK, S_COAST = 0, 1, 2, 3


class TargetTracker:
    """
    confirm_n: 连续检出多少帧才算锁定(经验 3;静态识别题可 5)
    lost_n:    连续丢多少帧才判丢失回搜索(经验 5;快速目标 3)
    max_jump:  相邻帧允许的最大跳变 px,超过视为误检丢弃(经验 = 目标速度*帧间隔*2 + 20)
    roi_pad:   ROI 半径相对目标框的放大量 px(经验 = 目标尺寸的 0.5~1 倍)
    """

    def __init__(self, confirm_n=3, lost_n=5, max_jump=80, roi_pad=40,
                 frame_w=320, frame_h=240):
        self.confirm_n, self.lost_n = confirm_n, lost_n
        self.max_jump, self.roi_pad = max_jump, roi_pad
        self.fw, self.fh = frame_w, frame_h
        self.state = S_SEARCH
        self.hit = self.miss = 0
        self.cx = self.cy = self.w = self.h = 0

    def roi(self):
        """当前应检测的窗口 [x,y,w,h]。搜索态=全图;锁定态=目标邻域。"""
        if self.state in (S_SEARCH, S_CANDIDATE):
            return [0, 0, self.fw, self.fh]
        pad = self.roi_pad
        x = int(max(0, self.cx - self.w / 2 - pad))
        y = int(max(0, self.cy - self.h / 2 - pad))
        w = int(min(self.fw - x, self.w + 2 * pad))
        h = int(min(self.fh - y, self.h + 2 * pad))
        return [x, y, w, h]

    def feed(self, det):
        """每帧调用。det = (cx, cy, w, h) 或 None(本帧没检出)。
        返回 (locked, cx, cy):locked 为 True 时坐标可信(含 coast 顶帧)。"""
        if det is not None:
            cx, cy, w, h = det
            if self.state in (S_TRACK, S_COAST):
                # 跳变检查:突然出现的远处目标当误检
                if abs(cx - self.cx) + abs(cy - self.cy) > self.max_jump:
                    det = None
        if det is None:
            if self.state == S_TRACK:
                self.state = S_COAST
                self.miss = 1
            elif self.state == S_COAST:
                self.miss += 1
                if self.miss >= self.lost_n:
                    self.state = S_SEARCH
                    self.hit = 0
            elif self.state == S_CANDIDATE:
                self.state = S_SEARCH
                self.hit = 0
            return (self.state == S_COAST), self.cx, self.cy

        cx, cy, w, h = det
        self.cx, self.cy, self.w, self.h = cx, cy, w, h
        if self.state == S_SEARCH:
            self.state = S_CANDIDATE
            self.hit = 1
        elif self.state == S_CANDIDATE:
            self.hit += 1
            if self.hit >= self.confirm_n:
                self.state = S_TRACK
        else:
            self.state = S_TRACK
            self.miss = 0
        return (self.state == S_TRACK), self.cx, self.cy


def pick_best(blobs, score_fn):
    """多候选选优的通用写法:score_fn(b) 返回分数,None 表示不合格。
    典型评分 = 面积权重 + 长宽比接近度 + 离上帧位置近(用 tracker.cx/cy)。"""
    best, best_s = None, -1
    for b in blobs:
        s = score_fn(b)
        if s is not None and s > best_s:
            best, best_s = b, s
    return best


# ---- 组合骨架(检测 → 状态机 → 滤波 → 输出)----
# trk = TargetTracker(frame_w=320, frame_h=240)
# kf = AlphaBeta(0.5)
# while True:
#     img = cam.read()
#     r = trk.roi()
#     blobs = img.find_blobs(TH, roi=r, pixels_threshold=200)   # ROI 内检测,提速关键
#     det = None
#     b = pick_best(blobs, my_score)
#     if b:
#         det = (b[0] + b[2] / 2, b[1] + b[3] / 2, b[2], b[3])  # MaixPy 下标;CanMV 用 b.cx()
#     locked, cx, cy = trk.feed(det)
#     if locked:
#         x, y = (kf.update(cx, cy, dt) if det else kf.coast(dt))
#         ...PID/串口输出...
#     else:
#         kf.reset(); gimbal.hold(); ...发丢失帧 Z0...
