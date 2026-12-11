"""Mode B：多層流動音浪繪圖。與 firmware/src/modes/mode_b/mode_b_draw.h 逐行對應。

AA（對應韌體的 PERF_MODEB_AA）為 True 時開啟反鋸齒：座標用 1/8 像素，線段上下邊緣的像素
依覆蓋率和背景混色（drawPixel），完整覆蓋的中段照舊用 fillRect。層交錯處只和背景混色，
可能有輕微暗邊。電腦端用 python -m pc --aa 開啟，要和燒錄的韌體設定一致預覽才會相同。
"""

from . import spec

AA = False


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
