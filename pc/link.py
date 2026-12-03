"""電腦端的序列埠連線：送出幀、讀取 ESP32 回報的目前模式。"""

from . import config
from .protocol import ReportReader


class SerialLink:
    def __init__(self, port):
        try:
            import serial
        except ImportError as error:
            raise RuntimeError("使用 --serial 需要 pyserial：python -m pip install -r requirements.txt") from error
        # write_timeout=0 為非阻塞寫入；序列埠忙碌時丟棄這一幀，不拖慢預覽。
        self.port = serial.Serial(port, config.SERIAL_BAUD, timeout=0, write_timeout=0)
        self.name = port
        self.reader = ReportReader()
        self.dropped = 0

    def send(self, packet):
        try:
            self.port.write(packet)
        except Exception:  # 非阻塞寫入逾時：這一幀沒送出，下一幀會帶最新狀態。
            self.dropped += 1

    def poll_mode(self):
        """讀完目前收到的位元組，回傳最後一次有效的模式回報；沒有則回傳 None。"""
        mode = None
        data = self.port.read(self.port.in_waiting or 0)
        for byte in data:
            reported = self.reader.feed(byte)
            if reported is not None:
                mode = reported
        return mode

    def close(self):
        self.port.close()
