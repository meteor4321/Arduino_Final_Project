"""Mode B：多層流動音浪繪圖。與 firmware/src/modes/mode_b/mode_b_draw.h 逐行對應。

COLUMN（對應韌體的 PERF_MODEB_COLUMN）為 True 時改用方案 9：每一欄在記憶體合成舊幀與新幀的顏色，
只把有變色的列用 writeColumn 一次寫入（中間沒變色的列不超過 COLUMN_GAP 就合併）。這時反鋸齒的
邊緣和實際的下層顏色混色，層交錯處不會有暗邊。2026-12-11 起為預設，python -m pc --no-column 關閉。

AA（對應韌體的 PERF_MODEB_AA）為 True 時開啟反鋸齒：座標用 1/8 像素，線段上下邊緣的像素
依覆蓋率和背景混色（drawPixel），完整覆蓋的中段照舊用 fillRect。層交錯處只和背景混色，
可能有輕微暗邊。電腦端用 python -m pc --aa 開啟，要和燒錄的韌體設定一致預覽才會相同。
"""

from functools import lru_cache

from ...gfx import blend565
from . import spec

# 混色結果和 blend565 完全相同，只是快取起來，讓電腦預覽跟得上送幀頻率（韌體直接呼叫 blend565）
blend565_cached = lru_cache(maxsize=8192)(blend565)

AA = False
COLUMN = True


class View:

    def __init__(self):
        self.reset()

    def reset(self):

        # 反鋸齒時記錄 1/8 像素座標，否則記錄整數像素座標
        center = spec.CENTER_Y << spec.AA_BITS if AA else spec.CENTER_Y

        self.prev = [
            [
                center
                for _ in range(spec.SEGMENTS)
            ]
            for _ in range(spec.LAYERS)
        ]

        self.valid = False


def begin(gfx, view):

    gfx.fillScreen(spec.BG_565)

    gfx.drawFastHLine(
        spec.WAVE_X,
        spec.CENTER_Y,
        spec.SEGMENTS * spec.SUB_STEP,
        spec.GRID_565
    )

    view.reset()


# 反鋸齒：畫一段 [top8, bottom8)（1/8 像素）的線段，邊緣像素依覆蓋率混色
def draw_span_aa(gfx, x, top8, bottom8, k):

    top = top8 >> spec.AA_BITS
    top_frac = top8 & (spec.AA_LEVELS - 1)

    bottom = bottom8 >> spec.AA_BITS
    bottom_frac = bottom8 & (spec.AA_LEVELS - 1)

    full_top = top

    # 上緣：覆蓋率 AA_LEVELS - top_frac
    if top_frac > 0:

        gfx.drawPixel(
            x,
            top,
            spec.AA_565[k][spec.AA_LEVELS - top_frac]
        )

        full_top = top + 1

    # 完整覆蓋的中段
    if bottom > full_top:

        gfx.fillRect(
            x,
            full_top,
            spec.SUB_STEP,
            bottom - full_top,
            spec.WAVE_565[k]
        )

    # 下緣：覆蓋率 bottom_frac
    if bottom_frac > 0:

        gfx.drawPixel(
            x,
            bottom,
            spec.AA_565[k][bottom_frac]
        )


# 方案 9：線段在這一欄碰到的像素列 [first, last]；top、bottom 是兩端座標的最小、最大值
def column_rows(top, bottom):

    if AA:
        return (
            top >> spec.AA_BITS,
            (bottom + (spec.LINE_WIDTH << spec.AA_BITS) - 1) >> spec.AA_BITS
        )

    return top, bottom + spec.LINE_WIDTH - 1


# 方案 9：把 buf 的第 first～last 列（buf[0] 是第 start 列）填成 color，超出範圍的列略過
def fill_rows(buf, start, first, last, color):

    a = max(first - start, 0)
    b = min(last - start, len(buf) - 1)

    for r in range(a, b + 1):
        buf[r] = color


# 方案 9：第 row 列以覆蓋率 coverage/8 和目前的下層顏色混色
def blend_row(buf, start, row, k, coverage):

    r = row - start

    if 0 <= r < len(buf):
        buf[r] = blend565_cached(buf[r], spec.WAVE_565[k], spec.AA_ALPHA[coverage])


# 方案 9：把一幀（座標 ys）的第 i 欄畫進 buf：背景、中心線，再由下往上疊三層
def paint_column(buf, start, ys, i, j):

    if start <= spec.CENTER_Y < start + len(buf):
        buf[spec.CENTER_Y - start] = spec.GRID_565

    for k in reversed(range(spec.LAYERS)):

        top = min(ys[k][j], ys[k][i])
        bottom = max(ys[k][j], ys[k][i])

        if AA:

            bottom8 = bottom + (spec.LINE_WIDTH << spec.AA_BITS)

            first = top >> spec.AA_BITS
            top_frac = top & (spec.AA_LEVELS - 1)

            last = bottom8 >> spec.AA_BITS
            bottom_frac = bottom8 & (spec.AA_LEVELS - 1)

            full_top = first

            if top_frac > 0:
                blend_row(buf, start, first, k, spec.AA_LEVELS - top_frac)
                full_top = first + 1

            fill_rows(buf, start, full_top, last - 1, spec.WAVE_565[k])

            if bottom_frac > 0:
                blend_row(buf, start, last, k, bottom_frac)

        else:

            fill_rows(
                buf,
                start,
                top,
                bottom + spec.LINE_WIDTH - 1,
                spec.WAVE_565[k]
            )


# 方案 9：重畫第 i 欄，只寫舊幀與新幀顏色不同的列
def draw_column(gfx, view, current, i, j, x):

    # 1. 舊、新線段在這一欄碰到的列區間
    spans = []

    for k in range(spec.LAYERS):

        if view.valid:
            spans.append(column_rows(
                min(view.prev[k][j], view.prev[k][i]),
                max(view.prev[k][j], view.prev[k][i])
            ))

        spans.append(column_rows(
            min(current[k][j], current[k][i]),
            max(current[k][j], current[k][i])
        ))

    spans.sort()

    # 2. 間隔不超過 COLUMN_GAP 的區間合併成一組
    groups = []

    for first, last in spans:

        if groups and first <= groups[-1][1] + 1 + spec.COLUMN_GAP:
            groups[-1][1] = max(groups[-1][1], last)
        else:
            groups.append([first, last])

    # 3. 每組分別合成舊、新顏色，有變色的列（間隔不超過 COLUMN_GAP 的合併）一次寫入
    for start, end in groups:

        n = end - start + 1

        new = [spec.BG_565] * n
        paint_column(new, start, current, i, j)

        # 剛 begin() 時畫面只有背景與中心線，舊幀不疊任何音浪
        old = [spec.BG_565] * n

        if view.valid:
            paint_column(old, start, view.prev, i, j)
        elif start <= spec.CENTER_Y < start + n:
            old[spec.CENTER_Y - start] = spec.GRID_565

        run_start = -1
        run_end = -1

        for r in range(n):

            if old[r] == new[r]:
                continue

            if run_start >= 0 and r - run_end - 1 <= spec.COLUMN_GAP:
                run_end = r
                continue

            if run_start >= 0:
                gfx.writeColumn(
                    x,
                    start + run_start,
                    run_end - run_start + 1,
                    new[run_start:run_end + 1]
                )

            run_start = r
            run_end = r

        if run_start >= 0:
            gfx.writeColumn(
                x,
                start + run_start,
                run_end - run_start + 1,
                new[run_start:run_end + 1]
            )


def draw(gfx, view, payload):

    phase, amps = spec.decode_payload(payload)

    # 依相位與振幅逐像素計算三層音浪的座標
    if AA:
        current = [
            [
                spec.wave_y8(phase, amps[k], k, i)
                for i in range(spec.SEGMENTS)
            ]
            for k in range(spec.LAYERS)
        ]
    else:
        current = [
            [
                spec.wave_y(phase, amps[k], k, i)
                for i in range(spec.SEGMENTS)
            ]
            for k in range(spec.LAYERS)
        ]

    for i in range(spec.SEGMENTS):

        j = max(0, i - 1)

        x = spec.WAVE_X + i * spec.SUB_STEP

        changed = not view.valid

        for k in range(spec.LAYERS):

            if (
                current[k][i] != view.prev[k][i]
                or current[k][j] != view.prev[k][j]
            ):
                changed = True

        if not changed:
            continue

        if COLUMN:
            draw_column(gfx, view, current, i, j, x)
            continue

        # 清除所有舊音浪
        if view.valid:

            for k in range(spec.LAYERS):

                top = min(
                    view.prev[k][j],
                    view.prev[k][i]
                )

                bottom = max(
                    view.prev[k][j],
                    view.prev[k][i]
                )

                if AA:
                    # 涵蓋線段碰到的每一個像素（包含邊緣的混色像素）
                    first = top >> spec.AA_BITS
                    last = (bottom + (spec.LINE_WIDTH << spec.AA_BITS) - 1) >> spec.AA_BITS

                    gfx.fillRect(
                        x,
                        first,
                        spec.SUB_STEP,
                        last - first + 1,
                        spec.BG_565
                    )
                else:
                    gfx.fillRect(
                        x,
                        top,
                        spec.SUB_STEP,
                        bottom - top + spec.LINE_WIDTH,
                        spec.BG_565
                    )

        # 恢復中心線
        gfx.drawFastHLine(
            x,
            spec.CENTER_Y,
            spec.SUB_STEP,
            spec.GRID_565
        )

        # 紫色在後，青色在前
        for k in reversed(range(spec.LAYERS)):

            top = min(
                current[k][j],
                current[k][i]
            )

            bottom = max(
                current[k][j],
                current[k][i]
            )

            if AA:
                draw_span_aa(
                    gfx,
                    x,
                    top,
                    bottom + (spec.LINE_WIDTH << spec.AA_BITS),
                    k
                )
            else:
                gfx.fillRect(
                    x,
                    top,
                    spec.SUB_STEP,
                    bottom - top + spec.LINE_WIDTH,
                    spec.WAVE_565[k]
                )

    view.prev = current
    view.valid = True
