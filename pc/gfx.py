"""RGB565 色彩工具與 TFT 畫面模擬（兩種模式共用）。

Rgb565Canvas 的方法名稱與行為和 Adafruit_GFX 相同（含邊界裁切）。模式的繪圖程式只能
呼叫這裡有的方法，因為韌體也只保證有這幾個：fillScreen、fillRect、drawFastHLine、
drawFastVLine、drawPixel，以及 writeColumn（一次寫入一段垂直像素；韌體端是自由函式
writeColumn(gfx, x, y, h, colors)，用 setAddrWindow＋writePixels 實作）。
需要新的繪圖原語時，兩邊要一起加，並更新 host 測試的 MockGfx。
韌體對應的色彩工具在 firmware/src/gfx_util.h。
"""

from . import config


def rgb565(rgb):
    """RGB888 → RGB565，與 Adafruit color565() 相同的截斷方式。"""
    r, g, b = (int(round(c)) for c in rgb)
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def blend565(c1, c2, a):
    """在 RGB565 分量上做整數混色，a 為 0～255；韌體使用完全相同的公式。"""
    r1, g1, b1 = (c1 >> 11) & 0x1F, (c1 >> 5) & 0x3F, c1 & 0x1F
    r2, g2, b2 = (c2 >> 11) & 0x1F, (c2 >> 5) & 0x3F, c2 & 0x1F
    inv = 255 - a
    r = (r1 * inv + r2 * a + 127) // 255
    g = (g1 * inv + g2 * a + 127) // 255
    b = (b1 * inv + b2 * a + 127) // 255
    return (r << 11) | (g << 5) | b


class Rgb565Canvas:
    """以 numpy 陣列模擬 TFT 的 RGB565 畫面記憶體。"""

    def __init__(self, np, width=config.SCREEN_W, height=config.SCREEN_H):
        self.np = np
        self.width = width
        self.height = height
        self.pixels = np.zeros((height, width), dtype=np.uint16)

    def fillScreen(self, color):
        self.pixels[:] = color

    def fillRect(self, x, y, w, h, color):
        x0, y0 = max(x, 0), max(y, 0)
        x1, y1 = min(x + w, self.width), min(y + h, self.height)
        if x0 < x1 and y0 < y1:
            self.pixels[y0:y1, x0:x1] = color

    def drawFastHLine(self, x, y, w, color):
        self.fillRect(x, y, w, 1, color)

    def drawFastVLine(self, x, y, h, color):
        self.fillRect(x, y, 1, h, color)

    def drawPixel(self, x, y, color):
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y, x] = color

    def writeColumn(self, x, y, h, colors):
        """從 (x, y) 往下寫 h 個像素，顏色依序取自 colors（韌體：setAddrWindow＋writePixels）。"""
        for n in range(h):
            self.drawPixel(x, y + n, colors[n])

    def to_rgb888(self):
        """把 RGB565 擴展回 8 位元，作為面板顯示顏色的近似。"""
        np = self.np
        p = self.pixels.astype(np.uint32)
        r, g, b = (p >> 11) & 0x1F, (p >> 5) & 0x3F, p & 0x1F
        rgb = np.stack(((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)), axis=-1)
        return rgb.astype(np.uint8)
