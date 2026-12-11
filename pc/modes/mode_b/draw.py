
"""Mode B：多層流動音浪繪圖。"""

from . import spec


class View:

    def __init__(self):
        self.reset()

    def reset(self):

        self.prev = [
            [
                spec.CENTER_Y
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


def draw(gfx, view, payload):

    phase, amps = spec.decode_payload(payload)

    # 依相位與振幅逐像素計算三層音浪的座標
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

            gfx.fillRect(
                x,
                top,
                spec.SUB_STEP,
                bottom - top + spec.LINE_WIDTH,
                spec.WAVE_565[k]
            )

    view.prev = current
    view.valid = True
