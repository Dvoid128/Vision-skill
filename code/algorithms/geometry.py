# geometry.py — 四边形/单应/坐标映射(纯 Python,平台无关)
#
# 覆盖:角点排序、四边形合法性校验(25E 验证过的逻辑,去 numpy 化)、
#       4 点单应标定 + 像素→物理坐标映射(打靶画圆/棋盘/测量题的核心积木)、
#       已知宽度测距。

import math


def order_points(pts):
    """4 个 (x,y) 排成 [左上,右上,右下,左下]。"""
    s = sorted(pts, key=lambda p: p[0] + p[1])
    tl, br = s[0], s[3]
    d = sorted(pts, key=lambda p: p[0] - p[1])
    bl, tr = d[0], d[3]
    return [tl, tr, br, bl]


def quad_valid(pts, min_edge=10, angle_tol=35):
    """四边形合法性:边长下限 + 四角接近 90°(容差 angle_tol 度)。
    pts 需已 order_points。白底黑框题的误检杀手锏。"""
    for i in range(4):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % 4]
        if math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2) < min_edge:
            return False
    for i in range(4):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % 4]
        x2, y2 = pts[(i + 2) % 4]
        v1x, v1y = x1 - x0, y1 - y0
        v2x, v2y = x2 - x1, y2 - y1
        n1 = math.sqrt(v1x * v1x + v1y * v1y)
        n2 = math.sqrt(v2x * v2x + v2y * v2y)
        if n1 < 1e-6 or n2 < 1e-6:
            return False
        c = (v1x * v2x + v1y * v2y) / (n1 * n2)
        c = max(-1.0, min(1.0, c))
        if abs(math.degrees(math.acos(c)) - 90) > angle_tol:
            return False
    return True


def _solve8(A, b):
    """8x8 高斯消元(带主元选取),解单应参数用。"""
    n = 8
    M = [A[i][:] + [b[i]] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-12:
            return None
        M[col], M[piv] = M[piv], M[col]
        pv = M[col][col]
        for j in range(col, n + 1):
            M[col][j] /= pv
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                for j in range(col, n + 1):
                    M[r][j] -= f * M[col][j]
    return [M[i][n] for i in range(n)]


def homography_from_4pts(src, dst):
    """4 组对应点求单应 H(3x3,h22=1)。src=像素角点(order_points 后),
    dst=物理坐标(如 A4 内框 [(0,0),(21.0,0),(21.0,29.7),(0,29.7)],单位 cm)。
    返回 9 元素列表或 None。"""
    A, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    h = _solve8(A, b)
    if h is None:
        return None
    return [h[0], h[1], h[2], h[3], h[4], h[5], h[6], h[7], 1.0]


def apply_h(H, x, y):
    """像素 → 物理坐标(或反向,取决于标定方向)。"""
    w = H[6] * x + H[7] * y + H[8]
    if abs(w) < 1e-12:
        return 0.0, 0.0
    return ((H[0] * x + H[1] * y + H[2]) / w,
            (H[3] * x + H[4] * y + H[5]) / w)


def invert_h(H):
    """3x3 伴随矩阵求逆(物理→像素,画圆轨迹逆映射用)。"""
    a, b, c, d, e, f, g, h, i = H
    A = e * i - f * h; B = c * h - b * i; C = b * f - c * e
    D = f * g - d * i; E = a * i - c * g; F = c * d - a * f
    G = d * h - e * g; Hh = b * g - a * h; I = a * e - b * d
    det = a * A + b * D + c * G
    if abs(det) < 1e-12:
        return None
    return [A / det, B / det, C / det, D / det, E / det, F / det, G / det, Hh / det, I / det]


def dist_by_width(width_px, width_real, focal_px):
    """已知实际宽度的粗测距:D = f * W / w。
    focal_px 标定:已知距离 D0 摆放目标测 w0 → f = D0*w0/W。
    精度 5% 级,够"接近到 30cm 内提示"类需求;cm 级精度用 PnP/单应。"""
    if width_px <= 0:
        return -1.0
    return focal_px * width_real / width_px


def circle_traj(cx_phys, cy_phys, r_phys, n, H_inv=None):
    """画圆轨迹生成:物理系圆 → n 个点;给 H_inv(物理→像素)则返回像素点序列。
    2025E发挥3/2026吉D发挥2(激光沿靶面圆弧)的直接积木:
    云台按这些点序列逐点伺服,配合车程/时间同步推进索引。"""
    pts = []
    for k in range(n):
        a = 2 * math.pi * k / n
        px = cx_phys + r_phys * math.cos(a)
        py = cy_phys + r_phys * math.sin(a)
        if H_inv is not None:
            px, py = apply_h(H_inv, px, py)
        pts.append((px, py))
    return pts


# ---- 打靶题标准用法 ----
# corners = order_points(检测到的黑框 4 角点)
# if quad_valid(corners):
#     H = homography_from_4pts(corners, [(0,0),(TARGET_W,0),(TARGET_W,TARGET_H),(0,TARGET_H)])
#     # 靶心物理坐标已知(如 A4 中心) → H_inv 映回像素 → 得到靶心像素点(比直接找红点稳)
#     Hi = invert_h(H)
#     bull_px = apply_h(Hi, TARGET_W/2, TARGET_H/2)
#     traj = circle_traj(TARGET_W/2, TARGET_H/2, 4.0, 36, Hi)   # 直径8cm圆 → 36 个像素点
