"""TFT 顯示規格：電腦預覽與 ESP32 韌體共用的版面、RGB565 色表、字型與序列埠封包。

這個檔案是唯一的規格來源。顏色與時間參數直接取自 test_spectrum_bars.py，
修改那邊的 BAR_COLORS、TRAIL_*、MAX_HEIGHT_RATIO 等設定後，執行

    python tft_spec.py

重新產生 firmware/spectrum_tft/tft_spec.h，讓韌體與預覽保持一致。
預覽啟動時也會比對標頭檔，內容過期時會提醒。
"""

from pathlib import Path

import test_spectrum_bars as core


# ── 螢幕與版面（ST7789 2.4 吋 240×320，setRotation(1) 橫向使用 → 320×240）──
SCREEN_ROTATION = 1  # Adafruit_ST7789 / TFT_eSPI 的 setRotation 值；1 為橫向。
SCREEN_W = 320  # 旋轉後的寬度（像素）
SCREEN_H = 240  # 旋轉後的高度（像素）

BAND_COUNT = core.BAND_COUNT
CHART_LEFT = 8  # 第一根柱子所在格位的左緣 x
SLOT_W = (SCREEN_W - CHART_LEFT * 2) // BAND_COUNT  # 每根柱子占用的格寬（含間隙）
BAR_GAP = max(0, min(core.BAR_GAP_PX, SLOT_W - 1))  # 相鄰柱子間隙，沿用 BAR_GAP_PX
BAR_W = SLOT_W - BAR_GAP  # 柱寬
CHART_TOP = 6  # 柱子可到達的最上方 y
BASELINE_Y = 224  # 基準線所在列；柱子畫在這一列的上方
CHART_H = BASELINE_Y - CHART_TOP
MAX_BAR_H = round(CHART_H * core.MAX_HEIGHT_RATIO)  # 滿格柱高，沿用 MAX_HEIGHT_RATIO
LABEL_Y = BASELINE_Y + 4  # 頻率標籤上緣 y

# 殘影在 TFT 上以等高的色階矩形近似垂直漸層；段數越多越平滑，但每柱多畫幾個矩形。
TRAIL_STEPS = 12

# ── 序列埠封包 ──
SERIAL_BAUD = 115200
PACKET_SYNC = (0xA5, 0x5A)
# 同步碼 2 + 序號 1 + 柱高 16 + 殘影 16 + 峰值亮度 16 + CRC 1
PACKET_SIZE = 2 + 1 + BAND_COUNT * 3 + 1
SIGNAL_TIMEOUT_MS = 500  # ESP32 超過這段時間沒收到有效封包就把畫面歸零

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
def rgb565(rgb):
    """RGB888 → RGB565，與 Adafruit color565() 相同的截斷方式。"""
    r, g, b = (int(round(c)) for c in rgb)
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def rgb565_to_rgb888(color):
    """面板顯示時的近似色：把 5／6 位元擴展回 8 位元（僅電腦預覽使用）。"""
    r, g, b = (color >> 11) & 0x1F, (color >> 5) & 0x3F, color & 0x1F
    return (r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)


def blend565(c1, c2, a):
    """在 RGB565 分量上做整數混色，a 為 0～255；韌體使用完全相同的公式。"""
    r1, g1, b1 = (c1 >> 11) & 0x1F, (c1 >> 5) & 0x3F, c1 & 0x1F
    r2, g2, b2 = (c2 >> 11) & 0x1F, (c2 >> 5) & 0x3F, c2 & 0x1F
    inv = 255 - a
    r = (r1 * inv + r2 * a + 127) // 255
    g = (g1 * inv + g2 * a + 127) // 255
    b = (b1 * inv + b2 * a + 127) // 255
    return (r << 11) | (g << 5) | b


BG_565 = rgb565(core.BACKGROUND_RGB)
PEAK_565 = rgb565(core.PEAK_RGB)
BASELINE_565 = rgb565((0x33, 0x48, 0x58))  # 沿用舊預覽的基準線色
LABEL_565 = rgb565((0xA8, 0xBB, 0xCA))  # 沿用舊預覽的標籤色
BAR_565 = tuple(rgb565(color) for color in core.BAR_COLORS)


def _trail_rgb(index, step):
    # 與舊預覽相同：alpha = TRAIL_OPACITY × progress^TRAIL_FADE_POWER，取每段中點。
    progress = (step + 0.5) / TRAIL_STEPS
    alpha = core.TRAIL_OPACITY * progress ** core.TRAIL_FADE_POWER
    return tuple(bg + (fg - bg) * alpha for bg, fg in zip(core.BACKGROUND_RGB, core.BAR_COLORS[index]))


TRAIL_565 = tuple(
    tuple(rgb565(_trail_rgb(index, step)) for step in range(TRAIL_STEPS))
    for index in range(BAND_COUNT)
)


def _label(hz):
    # 與舊預覽的 frequency_label 相同，但 10 kHz 以上省略小數，才放得進 19 px 的格寬。
    return f"{hz / 1000:.0f}k" if hz >= 10000 else core.frequency_label(hz)


def _band_labels():
    # 頻帶分界在 44.1／48 kHz 下相同（上限 16 kHz 低於奈奎斯特頻率），因此可以寫死成常數。
    import numpy as np
    edges = core.Spectrum(np, 48000, 1).edges
    labels = tuple(_label((lo * hi) ** 0.5) for lo, hi in zip(edges[:-1], edges[1:]))
    for label in labels:
        width = len(label) * FONT_ADVANCE - 1
        if width > SLOT_W or any(ch not in FONT_CHARS for ch in label):
            raise ValueError(f"頻率標籤 {label!r} 放不進 {SLOT_W} px 或含字型沒有的字元")
    return labels


BAND_LABELS = _band_labels()


def bar_x(index):
    return CHART_LEFT + index * SLOT_W + BAR_GAP // 2


def scale_height(value):
    """封包中的 0～255 → 像素高度，與韌體相同的整數換算。"""
    return (value * MAX_BAR_H + 127) // 255


# ── 封包 ──
class Frame:
    """一幀要送給 ESP32 的資料；欄位皆為 0～255 的整數，由低頻到高頻排列。"""

    __slots__ = ("seq", "bars", "trails", "highlights")

    def __init__(self, seq=0, bars=None, trails=None, highlights=None):
        zeros = [0] * BAND_COUNT
        self.seq = seq & 0xFF
        self.bars = list(bars or zeros)
        self.trails = list(trails or zeros)
        self.highlights = list(highlights or zeros)


def frame_from_smoother(smoother, seq=0):
    """把 DisplaySmoother 的狀態量化成封包欄位（柱高、殘影高度、峰值漸白程度）。"""
    np = smoother.np
    fractions = np.clip((smoother.levels - core.MIN_DB) / (core.MAX_DB - core.MIN_DB), 0, 1)

    def quantize(values):
        return [int(v) for v in np.rint(np.clip(values, 0, 1) * 255)]

    return Frame(seq, quantize(fractions), quantize(smoother.trails), quantize(smoother.highlights))


def crc8(data):
    """CRC-8（多項式 0x07，初值 0），韌體使用相同演算法。"""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def encode_frame(frame):
    body = bytes([frame.seq, *frame.bars, *frame.trails, *frame.highlights])
    return bytes(PACKET_SYNC) + body + bytes([crc8(body)])


def decode_frame(packet):
    """驗證並解析一個完整封包；格式或 CRC 錯誤時回傳 None（韌體同樣丟棄）。"""
    if len(packet) != PACKET_SIZE or tuple(packet[:2]) != PACKET_SYNC:
        return None
    body = packet[2:-1]
    if crc8(body) != packet[-1]:
        return None
    n = BAND_COUNT
    return Frame(body[0], body[1:1 + n], body[1 + n:1 + 2 * n], body[1 + 2 * n:1 + 3 * n])


# ── 產生韌體標頭檔 ──
HEADER_PATH = Path(__file__).resolve().parent / "firmware" / "spectrum_tft" / "tft_spec.h"


def _c_array(values, per_line=8):
    items = [f"0x{v:04X}" for v in values]
    lines = [", ".join(items[i:i + per_line]) for i in range(0, len(items), per_line)]
    return ",\n    ".join(lines)


def header_text():
    trail_rows = ",\n    ".join("{" + ", ".join(f"0x{v:04X}" for v in row) + "}" for row in TRAIL_565)
    font_rows = "\n    ".join(
        "{" + ", ".join(f"0x{r:X}" for r in rows) + f"}},  // '{ch}'" for ch, rows in zip(FONT_CHARS, FONT_ROWS)
    )
    labels = ", ".join(f'"{label}"' for label in BAND_LABELS)
    return f"""// 由 tft_spec.py 自動產生，請勿手動修改；改參數後執行 python tft_spec.py。
#pragma once
#include <stdint.h>

#define TFT_ROTATION {SCREEN_ROTATION}
#define SCREEN_W {SCREEN_W}
#define SCREEN_H {SCREEN_H}
#define BAND_COUNT {BAND_COUNT}
#define CHART_LEFT {CHART_LEFT}
#define SLOT_W {SLOT_W}
#define BAR_GAP {BAR_GAP}
#define BAR_W {BAR_W}
#define CHART_TOP {CHART_TOP}
#define BASELINE_Y {BASELINE_Y}
#define MAX_BAR_H {MAX_BAR_H}
#define LABEL_Y {LABEL_Y}
#define TRAIL_STEPS {TRAIL_STEPS}

#define SERIAL_BAUD {SERIAL_BAUD}
#define PACKET_SYNC0 0x{PACKET_SYNC[0]:02X}
#define PACKET_SYNC1 0x{PACKET_SYNC[1]:02X}
#define PACKET_SIZE {PACKET_SIZE}
#define SIGNAL_TIMEOUT_MS {SIGNAL_TIMEOUT_MS}

#define FONT_W {FONT_W}
#define FONT_H {FONT_H}
#define FONT_ADVANCE {FONT_ADVANCE}

static const uint16_t BG_565 = 0x{BG_565:04X};
static const uint16_t PEAK_565 = 0x{PEAK_565:04X};
static const uint16_t BASELINE_565 = 0x{BASELINE_565:04X};
static const uint16_t LABEL_565 = 0x{LABEL_565:04X};

static const uint16_t BAR_565[BAND_COUNT] = {{
    {_c_array(BAR_565)}
}};

static const uint16_t TRAIL_565[BAND_COUNT][TRAIL_STEPS] = {{
    {trail_rows}
}};

static const char FONT_CHARS[] = "{FONT_CHARS}";
static const uint8_t FONT_ROWS[][FONT_H] = {{
    {font_rows}
}};

static const char *const BAND_LABELS[BAND_COUNT] = {{{labels}}};
"""


def header_is_current():
    try:
        return HEADER_PATH.read_text(encoding="utf-8") == header_text()
    except OSError:
        return False


if __name__ == "__main__":
    HEADER_PATH.parent.mkdir(parents=True, exist_ok=True)
    HEADER_PATH.write_text(header_text(), encoding="utf-8", newline="\n")
    print(f"已更新 {HEADER_PATH}")
