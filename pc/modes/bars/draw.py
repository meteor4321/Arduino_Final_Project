"""柱狀頻譜模式（bars）的繪圖，與 firmware/src/modes/bars/bars_draw.h 逐行對應。

只用整數運算與 gfx.py 列出的繪圖原語；改這個檔案時，韌體那份要做同樣的修改。
"""

from . import spec

# 對應韌體的 PERF_DIRTY_SPAN：True＝只重畫每根柱子顏色有變的範圍（方案 3，預設），
# False＝舊路徑，整根重畫。兩條路徑畫出的畫面逐像素相同；tools/perf_sim.py 用它比較寫入量。
DIRTY_SPAN = True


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


def trailStep(trailTop, trailH, y):
    """回傳第 y 列落在殘影的第幾段，分段方式和 drawColumn 相同。呼叫時 trailTop ≤ y < BASELINE_Y。"""
    k = (y - trailTop) * spec.TRAIL_STEPS // trailH
    while k > 0 and trailTop + trailH * k // spec.TRAIL_STEPS > y:
        k -= 1
    while trailTop + trailH * (k + 1) // spec.TRAIL_STEPS <= y:
        k += 1
    return k


def columnColorAt(i, y, barH, trailH, color):
    """第 i 根柱子在第 y 列的顏色（依 drawColumn 的規則），y 介於圖表頂端與 BASELINE_Y 之間。"""
    trailTop = spec.BASELINE_Y - trailH
    barTop = spec.BASELINE_Y - barH
    if y < trailTop:
        return spec.BG_565
    if y >= barTop:
        return color
    return spec.TRAIL_565[i][trailStep(trailTop, trailH, y)]


def fillSpan(gfx, x, ys, ye, y0, y1, color):
    """畫 [ys, ye) 與 [y0, y1] 的交集。"""
    if ys < y0:
        ys = y0
    if ye > y1 + 1:
        ye = y1 + 1
    if ye > ys:
        gfx.fillRect(x, ys, spec.BAR_W, ye - ys, color)


def drawColumnSpan(gfx, i, barH, trailH, color, prevBarH, prevTrailH, prevColor):
    """只重畫新舊顏色不同的列：從上往下找第一個不同的列 y0、從下往上找最後一個 y1，
    再用 drawColumn 相同的分段方式畫，每段都截到 [y0, y1]。"""
    top = spec.BASELINE_Y - spec.MAX_BAR_H
    y0 = top
    while y0 < spec.BASELINE_Y and (columnColorAt(i, y0, barH, trailH, color)
                                    == columnColorAt(i, y0, prevBarH, prevTrailH, prevColor)):
        y0 += 1
    if y0 == spec.BASELINE_Y:
        return
    y1 = spec.BASELINE_Y - 1
    while (columnColorAt(i, y1, barH, trailH, color)
           == columnColorAt(i, y1, prevBarH, prevTrailH, prevColor)):
        y1 -= 1
    x = spec.bar_x(i)
    trailTop = spec.BASELINE_Y - trailH
    barTop = spec.BASELINE_Y - barH
    fillSpan(gfx, x, top, trailTop, y0, y1, spec.BG_565)
    for k in range(spec.TRAIL_STEPS):
        ys = trailTop + trailH * k // spec.TRAIL_STEPS
        ye = trailTop + trailH * (k + 1) // spec.TRAIL_STEPS
        if ye > barTop:
            ye = barTop
        fillSpan(gfx, x, ys, ye, y0, y1, spec.TRAIL_565[i][k])
    if barH > 0:
        fillSpan(gfx, x, barTop, spec.BASELINE_Y, y0, y1, color)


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
        if DIRTY_SPAN:
            drawColumnSpan(gfx, i, barH, trailH, color, view.prevBarH[i], view.prevTrailH[i], view.prevColor[i])
        else:
            drawColumn(gfx, i, barH, trailH, color, view.prevTrailH[i])
        view.prevBarH[i] = barH
        view.prevTrailH[i] = trailH
        view.prevColor[i] = color
