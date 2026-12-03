"""模式 B 的繪圖（範本），與 firmware/src/modes/mode_b/mode_b_draw.h 逐行對應。"""

from . import spec


class View:
    def __init__(self):
        self.reset()

    def reset(self):
        self.prevW = 0


def begin(gfx, view):
    gfx.fillScreen(spec.BG_565)
    gfx.fillRect(spec.BAR_X, spec.BAR_Y, spec.BAR_W, spec.BAR_H, spec.TRACK_565)
    view.reset()


def draw(gfx, view, payload):
    w = spec.level_width(payload[0])
    if w > view.prevW:
        gfx.fillRect(spec.BAR_X + view.prevW, spec.BAR_Y, w - view.prevW, spec.BAR_H, spec.LEVEL_565)
    elif w < view.prevW:
        gfx.fillRect(spec.BAR_X + w, spec.BAR_Y, view.prevW - w, spec.BAR_H, spec.TRACK_565)
    view.prevW = w
