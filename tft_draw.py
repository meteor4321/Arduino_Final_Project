"""TFT 繪圖邏輯與 RGB565 畫布模擬。

`begin_screen()`、`draw_frame()` 與 firmware/spectrum_tft/spectrum_draw.h 逐行對應，
只使用 Adafruit_GFX／TFT_eSPI 都有的 fillScreen、fillRect、drawFastHLine、drawPixel，
並且只用整數運算，確保電腦預覽與 ESP32 畫出的像素相同。
"""

import tft_spec as spec


class Rgb565Canvas:
    """以 numpy 陣列模擬 TFT 的 RGB565 畫面記憶體，介面與 Adafruit_GFX 相同（含邊界裁切）。"""

    def __init__(self, np, width=spec.SCREEN_W, height=spec.SCREEN_H):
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

    def drawPixel(self, x, y, color):
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y, x] = color

    def to_rgb888(self):
        """把 RGB565 擴展回 8 位元，作為面板實際顯示顏色的近似。"""
        np = self.np
        p = self.pixels.astype(np.uint32)
        r, g, b = (p >> 11) & 0x1F, (p >> 5) & 0x3F, p & 0x1F
        rgb = np.stack(((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)), axis=-1)
        return rgb.astype(np.uint8)


class SpectrumView:
    """記住每根柱子上次畫的狀態，只重畫有變化的柱子（對應韌體的 SpectrumView）。"""

    def __init__(self):
        self.reset()

    def reset(self):
        self.prevBarH = [0] * spec.BAND_COUNT
        self.prevTrailH = [0] * spec.BAND_COUNT
        self.prevColor = [-1] * spec.BAND_COUNT


def drawText(gfx, x, y, text, color):
    for ch in text:
        index = spec.FONT_CHARS.find(ch)
        if index >= 0:
            for row in range(spec.FONT_H):
                bits = spec.FONT_ROWS[index][row]
                for col in range(spec.FONT_W):
                    if bits & (1 << (spec.FONT_W - 1 - col)):
                        gfx.drawPixel(x + col, y + row, color)
        x += spec.FONT_ADVANCE


def textWidth(text):
    return len(text) * spec.FONT_ADVANCE - 1


def begin_screen(gfx, view):
    """開機或重置時畫一次的靜態內容：背景、基準線與頻率標籤。"""
    gfx.fillScreen(spec.BG_565)
    gfx.drawFastHLine(spec.CHART_LEFT, spec.BASELINE_Y, spec.SLOT_W * spec.BAND_COUNT, spec.BASELINE_565)
    for i in range(spec.BAND_COUNT):
        label = spec.BAND_LABELS[i]
        x = spec.CHART_LEFT + i * spec.SLOT_W + (spec.SLOT_W - textWidth(label)) // 2
        drawText(gfx, x, spec.LABEL_Y, label, spec.LABEL_565)
    view.reset()


def draw_column(gfx, i, barH, trailH, color, prevTrailH):
    x = spec.bar_x(i)
    w = spec.BAR_W
    trailTop = spec.BASELINE_Y - trailH
    barTop = spec.BASELINE_Y - barH
    prevTop = spec.BASELINE_Y - prevTrailH
    # 上一幀比較高時，先把露出的部分補回背景。
    if prevTop < trailTop:
        gfx.fillRect(x, prevTop, w, trailTop - prevTop, spec.BG_565)
    # 殘影：由上而下 TRAIL_STEPS 段，越接近柱底越濃；被主柱蓋住的部分不畫。
    for k in range(spec.TRAIL_STEPS):
        ys = trailTop + trailH * k // spec.TRAIL_STEPS
        ye = trailTop + trailH * (k + 1) // spec.TRAIL_STEPS
        if ye > barTop:
            ye = barTop
        if ye > ys:
            gfx.fillRect(x, ys, w, ye - ys, spec.TRAIL_565[i][k])
    if barH > 0:
        gfx.fillRect(x, barTop, w, barH, color)


def draw_frame(gfx, view, frame):
    for i in range(spec.BAND_COUNT):
        barH = spec.scale_height(frame.bars[i])
        trailH = spec.scale_height(frame.trails[i])
        if trailH < barH:
            trailH = barH
        color = spec.blend565(spec.BAR_565[i], spec.PEAK_565, frame.highlights[i])
        if barH == view.prevBarH[i] and trailH == view.prevTrailH[i] and color == view.prevColor[i]:
            continue
        draw_column(gfx, i, barH, trailH, color, view.prevTrailH[i])
        view.prevBarH[i] = barH
        view.prevTrailH[i] = trailH
        view.prevColor[i] = color
