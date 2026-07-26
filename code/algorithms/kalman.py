# kalman.py — 目标跟踪滤波器(纯 Python,MaixPy / CanMV MicroPython 通用,无 numpy 依赖)
#
# 电赛中卡尔曼解决的三个实际问题:
#   1. 检测抖动:单帧质心噪声 ±3~5px → 滤波后 ±1px 级,云台不再抖
#   2. 丢帧续航:偶尔几帧检测失败时,用预测值顶上,闭环不断流
#   3. 延迟补偿:视觉链路延迟 30~80ms,打运动靶必须打"预测位置"而不是"看到的位置"
#      —— predict_ahead(lag_s) 就是提前量,2023E/2026吉D 型追踪题的关键分
#
# 两个实现按需选:
#   AlphaBeta —— 默认首选。两个参数,手调直观,MCU 级算力,90% 场景够用
#   Kalman2D  —— 4 状态(x,y,vx,vy)标准卡尔曼。噪声特性明确/需要自适应增益时用


class AlphaBeta:
    """alpha-beta(g-h)滤波器,恒速模型。
    alpha: 位置修正强度 0~1,越大越信检测(响应快、噪声大)。经验初值 0.5
    beta : 速度修正强度,经验初值 alpha*alpha/(2-alpha) ≈ 0.17(临界阻尼关系)
    检测很稳时 alpha 降到 0.3;目标机动强时升到 0.7
    """

    def __init__(self, alpha=0.5, beta=None):
        self.alpha = alpha
        self.beta = beta if beta is not None else alpha * alpha / (2 - alpha)
        self.x = self.y = 0.0
        self.vx = self.vy = 0.0
        self.inited = False

    def reset(self):
        self.inited = False

    def update(self, zx, zy, dt):
        """每帧调用。zx,zy=本帧检测坐标(px);dt=距上帧秒。返回滤波后 (x, y)。"""
        if not self.inited:
            self.x, self.y = float(zx), float(zy)
            self.vx = self.vy = 0.0
            self.inited = True
            return self.x, self.y
        # 预测
        px = self.x + self.vx * dt
        py = self.y + self.vy * dt
        # 用残差修正位置与速度
        rx, ry = zx - px, zy - py
        self.x = px + self.alpha * rx
        self.y = py + self.alpha * ry
        if dt > 0:
            self.vx += self.beta * rx / dt
            self.vy += self.beta * ry / dt
        return self.x, self.y

    def coast(self, dt):
        """本帧没检测到:纯预测顶上(配合 tracker.py 的丢失计数,最多顶 3~5 帧)。"""
        self.x += self.vx * dt
        self.y += self.vy * dt
        return self.x, self.y

    def predict_ahead(self, lag_s):
        """延迟补偿:返回 lag_s 秒后的预测位置。lag_s = 视觉延迟 + 执行延迟,
        实测方法见 references/debugging-playbook.md;经验范围 0.03~0.10s。"""
        return self.x + self.vx * lag_s, self.y + self.vy * lag_s


class Kalman2D:
    """4 状态恒速卡尔曼 [x, y, vx, vy],观测 [x, y]。
    q: 过程噪声(目标机动性)。匀速靶 1~5;人手持/急转弯目标 20~50
    r: 观测噪声(检测抖动的方差,px^2)。静止目标下统计质心抖动:std≈2px → r=4
    q/r 比值决定跟随快慢:比值大→跟得紧噪声大;比值小→平滑但滞后
    """

    def __init__(self, q=5.0, r=4.0):
        self.q = q
        self.r = r
        self.s = [0.0, 0.0, 0.0, 0.0]          # 状态
        # 协方差 P,初始大不确定度
        self.P = [[100.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
        self.inited = False

    def reset(self):
        self.inited = False
        self.P = [[100.0 if i == j else 0.0 for j in range(4)] for i in range(4)]

    def _predict(self, dt):
        s, P, q = self.s, self.P, self.q
        # s = F s,F = [[1,0,dt,0],[0,1,0,dt],[0,0,1,0],[0,0,0,1]]
        s[0] += s[2] * dt
        s[1] += s[3] * dt
        # P = F P F' + Q(展开写避免通用矩阵库;Q 用分段常加速度模型的简化对角+耦合项)
        dt2 = dt * dt
        p = [row[:] for row in P]
        P[0][0] = p[0][0] + dt * (p[2][0] + p[0][2]) + dt2 * p[2][2] + q * dt2 * dt2 / 4
        P[0][2] = p[0][2] + dt * p[2][2] + q * dt2 * dt / 2
        P[2][0] = P[0][2]
        P[2][2] = p[2][2] + q * dt2
        P[1][1] = p[1][1] + dt * (p[3][1] + p[1][3]) + dt2 * p[3][3] + q * dt2 * dt2 / 4
        P[1][3] = p[1][3] + dt * p[3][3] + q * dt2 * dt / 2
        P[3][1] = P[1][3]
        P[3][3] = p[3][3] + q * dt2
        # x/y 两轴独立,交叉项保持 0(恒速模型下解耦,省一半计算)

    def update(self, zx, zy, dt):
        """每帧调用,返回滤波后 (x, y)。"""
        if not self.inited:
            self.s = [float(zx), float(zy), 0.0, 0.0]
            self.inited = True
            return zx, zy
        self._predict(dt)
        s, P, r = self.s, self.P, self.r
        # 两轴解耦后各自做 2 状态更新(位置观测):S = P00 + r
        for (ip, iv, z) in ((0, 2, zx), (1, 3, zy)):
            S = P[ip][ip] + r
            k_p = P[ip][ip] / S                # 位置增益
            k_v = P[iv][ip] / S                # 速度增益
            resid = z - s[ip]
            s[ip] += k_p * resid
            s[iv] += k_v * resid
            # P = (I-KH)P
            p00, p01 = P[ip][ip], P[ip][iv]
            p10, p11 = P[iv][ip], P[iv][iv]
            P[ip][ip] = (1 - k_p) * p00
            P[ip][iv] = (1 - k_p) * p01
            P[iv][ip] = p10 - k_v * p00
            P[iv][iv] = p11 - k_v * p01
        return s[0], s[1]

    def coast(self, dt):
        """无观测帧:仅预测。"""
        if self.inited:
            self._predict(dt)
        return self.s[0], self.s[1]

    def predict_ahead(self, lag_s):
        return self.s[0] + self.s[2] * lag_s, self.s[1] + self.s[3] * lag_s


# ---- 使用骨架(配合 tracker.py 的丢失管理)----
# kf = AlphaBeta(0.5)                        # 或 Kalman2D(q=5, r=4)
# LAG = 0.05                                 # 端到端延迟,实测后填
# t_prev = time.ticks_ms()
# while True:
#     ...检测得到 found, cx, cy...
#     now = time.ticks_ms(); dt = (now - t_prev) / 1000.0; t_prev = now
#     if found:
#         x, y = kf.update(cx, cy, dt)
#     else:
#         x, y = kf.coast(dt)                # 连续 coast 超过 5 帧应转丢失状态
#     aim_x, aim_y = kf.predict_ahead(LAG)   # 云台瞄这个点,不是 (x, y)
