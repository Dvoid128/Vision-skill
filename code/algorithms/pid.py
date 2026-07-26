# pid.py — 云台/底盘 PID(纯 Python,MaixPy / CanMV 通用)
#
# 电赛经验要点(都体现在实现里):
#   - 微分用"测量值微分"而不是误差微分 → 目标突变(检测跳变/切换目标)时不打舵
#   - 积分限幅 + 输出限幅分开 → 大偏差起步不积分饱和(打靶超调的主因)
#   - 死区:偏差小于 deadband 不动 → 光斑已在环内时云台不抖(评分按"在圆内"判)
#
# 云台舵机经验初值(视觉像素误差 → 舵机角增量,320x240 分辨率):
#   kp=0.05~0.15  ki=0.001~0.01  kd=0.01~0.05  out_limit=每周期最大角增量(如 2.0°)
#   先 kp(纯 P 能跟上但有静差/振荡边缘) → 加 kd 压振荡 → 最后加一点 ki 消静差

class PID:
    def __init__(self, kp, ki=0.0, kd=0.0, out_limit=None, i_limit=None, deadband=0.0):
        self.kp, self.ki, self.kd = kp, ki, kd
        self.out_limit = out_limit      # 输出绝对值上限(None 不限)
        self.i_limit = i_limit          # 积分项绝对值上限(None 取 out_limit)
        self.deadband = deadband        # 误差死区
        self._i = 0.0
        self._prev_meas = None

    def reset(self):
        self._i = 0.0
        self._prev_meas = None

    def compute(self, setpoint, measurement, dt):
        """返回控制量。setpoint=目标值(如图像中心x),measurement=当前值(如目标cx)。"""
        err = setpoint - measurement
        if abs(err) < self.deadband:
            err = 0.0
        # 积分(带限幅)
        self._i += self.ki * err * dt
        ilim = self.i_limit if self.i_limit is not None else self.out_limit
        if ilim is not None:
            self._i = max(-ilim, min(ilim, self._i))
        # 测量值微分(取负:测量升高等效误差降低)
        d = 0.0
        if self._prev_meas is not None and dt > 0:
            d = -(measurement - self._prev_meas) / dt
        self._prev_meas = measurement
        out = self.kp * err + self._i + self.kd * d
        if self.out_limit is not None:
            out = max(-self.out_limit, min(self.out_limit, out))
        return out


class IncrementalPID:
    """增量式 PID:输出为增量,适合下发给"角度累加"型云台或速度环。
    优点:切换模式无冲击,天然抗积分饱和。"""

    def __init__(self, kp, ki=0.0, kd=0.0, out_limit=None):
        self.kp, self.ki, self.kd = kp, ki, kd
        self.out_limit = out_limit
        self._e1 = self._e2 = 0.0

    def reset(self):
        self._e1 = self._e2 = 0.0

    def compute(self, setpoint, measurement):
        e = setpoint - measurement
        du = (self.kp * (e - self._e1)
              + self.ki * e
              + self.kd * (e - 2 * self._e1 + self._e2))
        self._e2, self._e1 = self._e1, e
        if self.out_limit is not None:
            du = max(-self.out_limit, min(self.out_limit, du))
        return du


class ServoGimbal:
    """两轴舵机云台封装:像素误差 → PID → 角度 → PWM 占空比。
    50Hz 舵机:0.5ms~2.5ms 脉宽 = 2.5%~12.5% 占空比 = 0°~180°(按舵机实测微调)。
    MaixPy: pwm.PWM(id, freq=50, duty=x);CanMV: PWM 用 duty_u16(占空比*65535/100)。
    传入 set_duty_x / set_duty_y 回调,平台无关。"""

    def __init__(self, set_duty_x, set_duty_y,
                 init_x=90.0, init_y=90.0,
                 x_range=(30.0, 150.0), y_range=(45.0, 135.0),
                 pid_x=None, pid_y=None):
        self.set_duty_x, self.set_duty_y = set_duty_x, set_duty_y
        self.ax, self.ay = init_x, init_y
        self.x_range, self.y_range = x_range, y_range     # 机械限位,必设!
        self.pid_x = pid_x or PID(0.08, 0.002, 0.02, out_limit=2.0, deadband=2.0)
        self.pid_y = pid_y or PID(0.08, 0.002, 0.02, out_limit=2.0, deadband=2.0)
        self.goto(init_x, init_y)

    @staticmethod
    def angle_to_duty(angle):
        return 2.5 + angle / 180.0 * 10.0     # 0°→2.5%, 180°→12.5%

    def goto(self, ax, ay):
        self.ax = max(self.x_range[0], min(self.x_range[1], ax))
        self.ay = max(self.y_range[0], min(self.y_range[1], ay))
        self.set_duty_x(self.angle_to_duty(self.ax))
        self.set_duty_y(self.angle_to_duty(self.ay))

    def track(self, target_px, target_py, center_x, center_y, dt):
        """每帧调用:让目标像素点回到图像中心。注意 y 方向符号按云台安装实测,
        方向反了就把对应轴 dt 前加负号(或交换 setpoint/measurement)。"""
        dx = self.pid_x.compute(center_x, target_px, dt)
        dy = self.pid_y.compute(center_y, target_py, dt)
        self.goto(self.ax + dx, self.ay - dy)   # 图像 y 向下为正,俯仰取反(按安装调)

    def hold(self):
        """丢失目标时保持当前角度并清 PID 状态,防止重捕获瞬间猛打。"""
        self.pid_x.reset()
        self.pid_y.reset()
