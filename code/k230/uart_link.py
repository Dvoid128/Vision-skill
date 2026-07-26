# uart_link.py — 庐山派 K230 CanMV 串口协议封装(团队 ASCII 帧,对接 MSPM0)
# 默认 UART2 = GPIO11(TX)/GPIO12(RX),GH1.25 座丝印"2",线序 V/R/T/G。
# 帧格式与 MaixCAM 版完全一致(templates/uart-protocol.md),下位机代码零改动。

import time
from machine import UART, FPIOA


class UartLink:
    def __init__(self, baud=115200, send_hz=50, tx_pin=11, rx_pin=12):
        fpioa = FPIOA()
        fpioa.set_function(tx_pin, FPIOA.UART2_TXD)
        fpioa.set_function(rx_pin, FPIOA.UART2_RXD)
        self.serial = UART(UART.UART2, baudrate=baud, bits=UART.EIGHTBITS,
                           parity=UART.PARITY_NONE, stop=UART.STOPBITS_ONE)
        self.min_interval_ms = 1000 // send_hz
        self._last_send = 0
        self._rxbuf = b""

    def ready(self):
        for _ in range(5):
            self.serial.write("X0Y0Z0E")
            time.sleep_ms(20)

    def send(self, x=0, y=0, flag=0, extra=""):
        now = time.ticks_ms()
        if time.ticks_diff(now, self._last_send) < self.min_interval_ms:
            return False
        self._last_send = now
        self.serial.write("X%dY%dZ%d%sE" % (int(x), int(y), int(flag), extra))
        return True

    def send_event(self, code):
        self.serial.write("X0Y0Z%dE" % int(code))

    def poll(self):
        """非阻塞收指令帧;CanMV read() 无数据返回 None(不是 b'')。"""
        data = self.serial.read()
        if data:
            self._rxbuf += data
            if len(self._rxbuf) > 128:
                self._rxbuf = self._rxbuf[-64:]
        out = []
        while True:
            e = self._rxbuf.find(b"E")
            if e < 0:
                break
            frame, self._rxbuf = self._rxbuf[:e], self._rxbuf[e + 1:]
            for pre in (b"M", b"T", b"K"):
                i = frame.rfind(pre)
                if i >= 0:
                    try:
                        out.append((chr(frame[i]), int(frame[i + 1:])))
                    except ValueError:
                        pass
                    break
        return out

    def deinit(self):
        self.serial.deinit()
