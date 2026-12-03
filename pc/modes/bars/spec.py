"""柱狀頻譜模式（bars）的 TFT 規格：版面、RGB565 色表、字型、payload 格式與韌體標頭檔。

這裡是 bars 畫面的唯一規格來源。python -m pc.gen_headers 會把它輸出成
firmware/src/generated/bars_spec.h（包在 namespace bars 裡），韌體與預覽因此一致。
"""

from functools import lru_cache

from ... import config as common
from ...gfx import blend565, rgb565  # noqa: F401  draw.py 經由 spec 取用
from . import config as cfg

# ── 版面（橫向 320×240）──
BAND_COUNT = cfg.BAND_COUNT
CHART_LEFT = 8  # 第一根柱子所在格位的左緣 x
SLOT_W = (common.SCREEN_W - CHART_LEFT * 2) // BAND_COUNT  # 每根柱子占用的格寬（含間隙）
BAR_GAP = max(0, min(cfg.BAR_GAP_PX, SLOT_W - 1))
BAR_W = SLOT_W - BAR_GAP
CHART_TOP = 6  # 柱子可到達的最上方 y
BASELINE_Y = 224  # 基準線所在列；柱子畫在這一列的上方
CHART_H = BASELINE_Y - CHART_TOP
MAX_BAR_H = round(CHART_H * cfg.MAX_HEIGHT_RATIO)
LABEL_Y = BASELINE_Y + 4

# 殘影以等高的色階矩形近似垂直漸層；段數越多越平滑，但每柱多畫幾個矩形。
TRAIL_STEPS = 12

# ── payload：柱高 16 B + 殘影高度 16 B + 峰值漸白程度 16 B，皆為 0～255 ──
PAYLOAD_SIZE = BAND_COUNT * 3

# ── 3×5 點陣字型（頻率標籤用）。每列 3 位元，最高位在左。 ──
FONT_W, FONT_H, FONT_ADVANCE = 3, 5, 4
FONT_CHARS = "0123456789.k"
FONT_ROWS = (
    (0b111, 0b101, 0b101, 0b101, 0b111),  # 0
    (0b010, 0b110, 0b010, 0b010, 0b111),  # 1
    (0b111, 0b001, 0b111, 0b100, 0b111),  # 2
    (0b111, 0b001, 0b111, 0b001, 0b111),  # 3
    (0b101, 0b101, 0b111, 0b001, 0b001),  # 4
    (0b111, 0b100, 0b111, 0b001, 0b111),  # 5
    (0b111, 0b100, 0b111, 0b101, 0b111),  # 6
    (0b111, 0b001, 0b001, 0b001, 0b001),  # 7
    (0b111, 0b101, 0b111, 0b101, 0b111),  # 8
    (0b111, 0b101, 0b111, 0b001, 0b111),  # 9
    (0b000, 0b000, 0b000, 0b000, 0b010),  # .
    (0b100, 0b101, 0b110, 0b101, 0b101),  # k
)

# ── 色彩 ──
BG_565 = rgb565(cfg.BACKGROUND_RGB)
PEAK_565 = rgb565(cfg.PEAK_RGB)
BASELINE_565 = rgb565((0x33, 0x48, 0x58))
LABEL_565 = rgb565((0xA8, 0xBB, 0xCA))
BAR_565 = tuple(rgb565(color) for color in cfg.BAR_COLORS)


def _trail_rgb(index, step):
    # alpha = TRAIL_OPACITY × progress^TRAIL_FADE_POWER，取每段中點。
    progress = (step + 0.5) / TRAIL_STEPS
    alpha = cfg.TRAIL_OPACITY * progress ** cfg.TRAIL_FADE_POWER
    return tuple(bg + (fg - bg) * alpha for bg, fg in zip(cfg.BACKGROUND_RGB, cfg.BAR_COLORS[index]))


TRAIL_565 = tuple(
    tuple(rgb565(_trail_rgb(index, step)) for step in range(TRAIL_STEPS))
    for index in range(BAND_COUNT)
)


def _label(hz):
    from .compute import frequency_label
    # 10 kHz 以上省略小數，才放得進 19 px 的格寬。
    return f"{hz / 1000:.0f}k" if hz >= 10000 else frequency_label(hz)


@lru_cache(maxsize=None)
def band_labels():
    """頻帶中心頻率標籤。分界在 44.1／48 kHz 下相同（上限 16 kHz），所以可以寫死成常數。"""
    import numpy as np
    from .compute import Spectrum
    edges = Spectrum(np, 48000, 1).edges
    labels = tuple(_label((lo * hi) ** 0.5) for lo, hi in zip(edges[:-1], edges[1:]))
    for label in labels:
        width = len(label) * FONT_ADVANCE - 1
        if width > SLOT_W or any(ch not in FONT_CHARS for ch in label):
            raise ValueError(f"頻率標籤 {label!r} 放不進 {SLOT_W} px 或含字型沒有的字元")
    return labels


def bar_x(index):
    return CHART_LEFT + index * SLOT_W + BAR_GAP // 2


def scale_height(value):
    """payload 的 0～255 → 像素高度，與韌體相同的整數換算。"""
    return (value * MAX_BAR_H + 127) // 255


def encode_payload(smoother):
    """把 DisplaySmoother 的狀態量化成 payload（柱高、殘影高度、峰值漸白程度）。"""
    np = smoother.np
    fractions = np.clip((smoother.levels - cfg.MIN_DB) / (cfg.MAX_DB - cfg.MIN_DB), 0, 1)
    parts = (fractions, smoother.trails, smoother.highlights)
    return bytes(int(v) for values in parts for v in np.rint(np.clip(values, 0, 1) * 255))


def decode_payload(payload):
    n = BAND_COUNT
    return payload[:n], payload[n:2 * n], payload[2 * n:3 * n]


def header_text():
    def arr(values, per_line=8):
        items = [f"0x{v:04X}" for v in values]
        return ",\n    ".join(", ".join(items[i:i + per_line]) for i in range(0, len(items), per_line))

    trail_rows = ",\n    ".join("{" + ", ".join(f"0x{v:04X}" for v in row) + "}" for row in TRAIL_565)
    font_rows = "\n    ".join(
        "{" + ", ".join(f"0x{r:X}" for r in rows) + f"}},  // '{ch}'" for ch, rows in zip(FONT_CHARS, FONT_ROWS)
    )
    labels = ", ".join(f'"{label}"' for label in band_labels())
    return f"""namespace bars {{

constexpr int BAND_COUNT = {BAND_COUNT};
constexpr int CHART_LEFT = {CHART_LEFT};
constexpr int SLOT_W = {SLOT_W};
constexpr int BAR_GAP = {BAR_GAP};
constexpr int BAR_W = {BAR_W};
constexpr int CHART_TOP = {CHART_TOP};
constexpr int BASELINE_Y = {BASELINE_Y};
constexpr int MAX_BAR_H = {MAX_BAR_H};
constexpr int LABEL_Y = {LABEL_Y};
constexpr int TRAIL_STEPS = {TRAIL_STEPS};
constexpr int PAYLOAD_SIZE = {PAYLOAD_SIZE};

constexpr int FONT_W = {FONT_W};
constexpr int FONT_H = {FONT_H};
constexpr int FONT_ADVANCE = {FONT_ADVANCE};

constexpr uint16_t BG_565 = 0x{BG_565:04X};
constexpr uint16_t PEAK_565 = 0x{PEAK_565:04X};
constexpr uint16_t BASELINE_565 = 0x{BASELINE_565:04X};
constexpr uint16_t LABEL_565 = 0x{LABEL_565:04X};

static const uint16_t BAR_565[BAND_COUNT] = {{
    {arr(BAR_565)}
}};

static const uint16_t TRAIL_565[BAND_COUNT][TRAIL_STEPS] = {{
    {trail_rows}
}};

static const char FONT_CHARS[] = "{FONT_CHARS}";
static const uint8_t FONT_ROWS[][FONT_H] = {{
    {font_rows}
}};

static const char *const BAND_LABELS[BAND_COUNT] = {{{labels}}};

}}  // namespace bars
"""
