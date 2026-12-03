"""柱狀頻譜模式（bars）的繪圖，與 firmware/src/modes/bars/bars_draw.h 逐行對應。

只用整數運算與 gfx.py 列出的繪圖原語；改這個檔案時，韌體那份要做同樣的修改。
"""

from . import spec


class View:
    """記住每根柱子上次畫的狀態，只重畫有變化的柱子（對應韌體的 bars::View）。"""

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


def begin(gfx, view):
    """切換到這個模式或逾時清空時呼叫：畫背景、基準線與頻率標籤。"""
    gfx.fillScreen(spec.BG_565)
    gfx.drawFastHLine(spec.CHART_LEFT, spec.BASELINE_Y, spec.SLOT_W * spec.BAND_COUNT, spec.BASELINE_565)
    labels = spec.band_labels()
    for i in range(spec.BAND_COUNT):
        label = labels[i]
        x = spec.CHART_LEFT + i * spec.SLOT_W + (spec.SLOT_W - textWidth(label)) // 2
        drawText(gfx, x, spec.LABEL_Y, label, spec.LABEL_565)
    view.reset()


def drawColumn(gfx, i, barH, trailH, color, prevTrailH):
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


def draw(gfx, view, payload):
    bars, trails, highlights = spec.decode_payload(payload)
    for i in range(spec.BAND_COUNT):
        barH = spec.scale_height(bars[i])
        trailH = spec.scale_height(trails[i])
        if trailH < barH:
            trailH = barH
        color = spec.blend565(spec.BAR_565[i], spec.PEAK_565, highlights[i])
        if barH == view.prevBarH[i] and trailH == view.prevTrailH[i] and color == view.prevColor[i]:
            continue
        drawColumn(gfx, i, barH, trailH, color, view.prevTrailH[i])
        view.prevBarH[i] = barH
        view.prevTrailH[i] = trailH
        view.prevColor[i] = color
