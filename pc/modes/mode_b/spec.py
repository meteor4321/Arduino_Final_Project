
"""Mode B：多層音浪資料格式。"""

from ...gfx import rgb565
from . import config as cfg


LAYERS = cfg.LAYERS
POINT_COUNT = cfg.POINT_COUNT

PAYLOAD_SIZE = LAYERS * POINT_COUNT

WAVE_X = cfg.WAVE_X
CENTER_Y = cfg.CENTER_Y
AMPLITUDE = cfg.AMPLITUDE
X_STEP = cfg.X_STEP
LINE_WIDTH = cfg.LINE_WIDTH

# 每兩個原始取樣點間插入三個繪圖區段
SUB_STEP = 1
SUB_COUNT = X_STEP // SUB_STEP

SEGMENTS = (
    (POINT_COUNT - 1) * SUB_COUNT + 1
)

BG_565 = rgb565(cfg.BACKGROUND_RGB)
GRID_565 = rgb565(cfg.GRID_RGB)

WAVE_565 = tuple(
    rgb565(c)
    for c in cfg.WAVE_COLORS
)


def encode_payload(waves):

    return bytes(
        round(
            (
                min(max(float(v), -1.0), 1.0)
                + 1.0
            ) * 127.5
        )
        for layer in waves
        for v in layer
    )


def value_y(value):

    return (
        CENTER_Y + AMPLITUDE
        - (value * AMPLITUDE * 2 + 127)
        // 255
    )


def segment_y(payload, layer, i):

    offset = layer * POINT_COUNT

    j = i // SUB_COUNT
    remainder = i % SUB_COUNT

    y0 = value_y(payload[offset + j])

    j1 = min(j + 1, POINT_COUNT - 1)

    y1 = value_y(payload[offset + j1])

    return (
        y0 * (SUB_COUNT - remainder)
        + y1 * remainder
        + SUB_COUNT // 2
    ) // SUB_COUNT


def header_text():

    colors = ", ".join(
        f"0x{c:04X}"
        for c in WAVE_565
    )

    return f"""namespace mode_b {{

constexpr int LAYERS = {LAYERS};
constexpr int POINT_COUNT = {POINT_COUNT};
constexpr int PAYLOAD_SIZE = {PAYLOAD_SIZE};

constexpr int WAVE_X = {WAVE_X};
constexpr int CENTER_Y = {CENTER_Y};
constexpr int AMPLITUDE = {AMPLITUDE};
constexpr int X_STEP = {X_STEP};
constexpr int LINE_WIDTH = {LINE_WIDTH};

constexpr int SUB_STEP = {SUB_STEP};
constexpr int SUB_COUNT = {SUB_COUNT};
constexpr int SEGMENTS = {SEGMENTS};

constexpr uint16_t BG_565 = 0x{BG_565:04X};
constexpr uint16_t GRID_565 = 0x{GRID_565:04X};

constexpr uint16_t WAVE_565[LAYERS] = {{
    {colors}
}};

}}  // namespace mode_b
"""
