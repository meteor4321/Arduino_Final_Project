"""TFT 畫面的模式分派，與 firmware/src/main.cpp 的 currentMode／onFrame／逾時邏輯對應。

ESP32 只畫「目前模式」的封包；切換模式時呼叫新模式的 begin() 重畫整個畫面。
"""

from .modes import MODES


class Screen:
    def __init__(self, gfx, mode=0):
        self.gfx = gfx
        self.views = [info.draw.View() for info in MODES]
        self.mode = mode
        self.begin()

    def begin(self):
        MODES[self.mode].draw.begin(self.gfx, self.views[self.mode])

    def set_mode(self, mode):
        self.mode = mode % len(MODES)
        self.begin()

    def on_frame(self, mode, payload):
        """收到 CRC 正確的幀：不是目前模式或長度不符就忽略，回傳是否有畫。"""
        if mode != self.mode or len(payload) != MODES[mode].payload_size:
            return False
        info = MODES[mode]
        info.draw.draw(self.gfx, self.views[mode], payload)
        return True

    def on_timeout(self):
        self.begin()
