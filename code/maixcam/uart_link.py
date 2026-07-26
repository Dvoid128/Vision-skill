# uart_link.py — MaixPy 串口协议封装(团队 ASCII 帧,对接 MSPM0)
# 帧格式见 templates/uart-protocol.md:X{x}Y{y}Z{flag}E,可扩展 A/D/N/S 字段。
# 特性:按板型自动选串口引脚;固定周期发送(无结果也发丢失帧=心跳);双向解析。

from maix import uart, pinmap, sys, err, time


class UartLink:
    def __init__(self, baud=115200, send_hz=50):
        if sys.device_id() == "maixcam2":
            pins = {"A21": "UART4_TX", "A22": "UART4_RX"}
            device = "/dev/ttyS4"
        else:  # maixcam / maixcam_pro —— 严禁用 UART0(开机日志+拉低不启动)
            pins = {"A19": "UART1_TX", "A18": "UART1_RX"}
            device = "/dev/ttyS1"
        for pin, func in pins.items():
            err.check_raise(pinmap.set_pin_function(pin, func), "set %s failed" % pin)
        self.serial = uart.UART(device, baud)
        self.min_interval_ms = 1000 // send_hz
        self._last_send = 0
        self._rxbuf = b""

    def ready(self):
        """开机握手:视觉板就绪后连发 5 帧零帧,MSPM0 以此判视觉上线。"""
        for _ in range(5):
            self.serial.write_str("X0Y0Z0E")
            time.sleep_ms(20)

    def send(self, x=0, y=0, flag=0, extra=""):
        """固定周期发送(调用频率高于 send_hz 时自动限流)。
        extra 追加字段,如 "A-125D480"。返回是否真的发了。"""
        now = time.ticks_ms()
        if now - self._last_send < self.min_interval_ms:
            return False
        self._last_send = now
        self.serial.write_str("X%dY%dZ%d%sE" % (int(x), int(y), int(flag), extra))
        return True

    def send_event(self, code):
        """事件帧(到位/完成等)不限流立即发;需要可靠时上层做 ACK 重发。"""
        self.serial.write_str("X0Y0Z%dE" % int(code))

    def poll(self):
        """非阻塞解析下位机指令帧(M{mode}E / T{n}E / K{code}E)。
        返回 (前缀字符, 整数值) 列表,可能为空。"""
        data = self.serial.read()
        if data:
            self._rxbuf += data
            if len(self._rxbuf) > 128:            # 防积压
                self._rxbuf = self._rxbuf[-64:]
        out = []
        while True:
            e = self._rxbuf.find(b"E")
            if e < 0:
                break
            frame, self._rxbuf = self._rxbuf[:e], self._rxbuf[e + 1:]
            # 找最后一个字母前缀开始的段(抗杂字节)
            for pre in (b"M", b"T", b"K"):
                i = frame.rfind(pre)
                if i >= 0:
                    try:
                        out.append((chr(frame[i]), int(frame[i + 1:])))
                    except ValueError:
                        pass
                    break
        return out
