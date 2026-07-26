# line_roi.py — 多 ROI 巡线误差提取 + 线型事件(平台无关,输入为二值判断回调)
#
# 结构:画面下/中/上三条横带 → 每带找黑线中心 → 加权得转向误差 + 线角度;
#       横带内黑像素占比突增 → 停止线/横线事件。灰度阵列思路的视觉版,
#       输出直接对接 templates/uart-protocol.md 的 X(误差)A(角度)Z(事件) 字段。
#
# 平台接线(把"这一带的线中心在哪"交给平台最快的 API):
#   MaixPy:  blobs = img.find_blobs(TH_BLACK, roi=band, pixels_threshold=50)
#            带内取最大 blob 的 cx → band_center_fn 返回 (cx, pixels)
#   CanMV:   同 find_blobs 写法(方法调用 b.cx());或 cv_lite 二值化后按列求和
#   cv2:     mask 行切片 → np.nonzero 均值

S_LINE, S_LOST, S_CROSS, S_STOP = 0, 1, 2, 3


class LineFollower:
    """
    bands: 三条检测带的 y 范围比例 [(0.75,0.95),(0.45,0.60),(0.15,0.30)]
           近带定权重大(控制),远带做预瞄。近带在图像底部(车头下方)。
    w_near/w_far: 误差加权。经验 0.7/0.3;速度快时远带权重加大(预瞄提前)。
    stop_ratio: 带内黑像素占带宽比例超过它 → 横线事件(经验 0.6)
    """

    def __init__(self, frame_w, frame_h,
                 bands=((0.75, 0.95), (0.45, 0.60), (0.15, 0.30)),
                 w_near=0.7, w_far=0.3, stop_ratio=0.6, lost_n=5):
        self.fw, self.fh = frame_w, frame_h
        self.bands = [
            (0, int(frame_h * y0), frame_w, int(frame_h * (y1 - y0)))
            for (y0, y1) in bands
        ]
        self.w_near, self.w_far = w_near, w_far
        self.stop_ratio = stop_ratio
        self.lost_n = lost_n
        self._miss = 0
        self._stop_cnt = 0

    def step(self, band_center_fn):
        """每帧调用。band_center_fn(roi) -> (cx, coverage) 或 None:
        cx=该带线中心 x(px);coverage=线宽占带宽比例(0~1),判横线用。
        返回 dict: state, err(px,右正), angle_deg(线倾角,右倾正), event
        """
        results = []
        for roi in self.bands:
            results.append(band_center_fn(roi))
        near, mid, far = results[0], results[1], results[2]

        # 横线/停止线:近带覆盖率突增(连续 2 帧确认)
        if near is not None and near[1] >= self.stop_ratio:
            self._stop_cnt += 1
        else:
            self._stop_cnt = 0
        if self._stop_cnt >= 2:
            return {"state": S_STOP, "err": 0.0, "angle_deg": 0.0, "event": "stop_line"}

        cx_mid = self.fw / 2
        if near is None and mid is None:
            self._miss += 1
            if self._miss >= self.lost_n:
                return {"state": S_LOST, "err": 0.0, "angle_deg": 0.0, "event": "lost"}
            # 短暂丢线沿用零误差(下位机应减速)
            return {"state": S_LINE, "err": 0.0, "angle_deg": 0.0, "event": "coast"}
        self._miss = 0

        # 加权误差
        e_near = (near[0] - cx_mid) if near else 0.0
        e_far = (far[0] - cx_mid) if far else ((mid[0] - cx_mid) if mid else e_near)
        err = self.w_near * e_near + self.w_far * e_far

        # 线角度:近带与远带中心连线的倾角(没有远带就用中带)
        import math
        top = far or mid
        angle = 0.0
        if near and top:
            dy = (self.bands[0][1] - (self.bands[2][1] if far else self.bands[1][1]))
            if dy != 0:
                angle = math.degrees(math.atan2(near[0] - top[0], dy))

        # 交叉:近带覆盖率中等偏大但中带正常(比停止线弱)——按题细化
        event = ""
        if near and near[1] > 0.35 and mid and mid[1] < 0.3:
            event = "cross?"
        return {"state": S_LINE, "err": err, "angle_deg": angle, "event": event}


# ---- MaixPy 接线示例 ----
# TH_BLACK = [[0, 40, -30, 30, -30, 30]]        # LAB 黑线经验初值(白底)
# lf = LineFollower(320, 240)
# def band_center(roi):
#     bs = img.find_blobs(TH_BLACK, roi=roi, pixels_threshold=50, merge=True)
#     if not bs: return None
#     b = max(bs, key=lambda x: x[2] * x[3])
#     return (b[0] + b[2] / 2, b[2] / roi[2])   # (中心x, 线宽占比)
# r = lf.step(band_center)
# # 发送: X{int(r['err'])} A{int(r['angle_deg']*10)} Z{2 if r['event']=='stop_line' else 1} E
