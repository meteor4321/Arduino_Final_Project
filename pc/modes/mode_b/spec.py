"""模式 B 的 TFT 規格（範本）：版面、色表與 payload 格式。

python -m pc.gen_headers 會把 header_text() 輸出成 firmware/src/generated/mode_b_spec.h。
"""

from ... import config as common
from ...gfx import rgb565
from . import config as cfg

# payload：1 B，音量 0～255
PAYLOAD_SIZE = 1

BAR_X = 20
BAR_W = common.SCREEN_W - BAR_X * 2
BAR_H = 40
BAR_Y = (common.SCREEN_H - BAR_H) // 2

BG_565 = rgb565(cfg.BACKGROUND_RGB)
TRACK_565 = rgb565(cfg.TRACK_RGB)
LEVEL_565 = rgb565(cfg.LEVEL_RGB)


def encode_payload(level_db):
    fraction = (level_db - cfg.LEVEL_MIN_DB) / (cfg.LEVEL_MAX_DB - cfg.LEVEL_MIN_DB)
    return bytes([round(min(max(fraction, 0.0), 1.0) * 255)])


def level_width(value):
    """payload 的 0～255 → 像素寬度，與韌體相同的整數換算。"""
    return (value * BAR_W + 127) // 255


def header_text():
    return f"""namespace mode_b {{

constexpr int PAYLOAD_SIZE = {PAYLOAD_SIZE};
constexpr int BAR_X = {BAR_X};
constexpr int BAR_Y = {BAR_Y};
constexpr int BAR_W = {BAR_W};
constexpr int BAR_H = {BAR_H};
constexpr uint16_t BG_565 = 0x{BG_565:04X};
constexpr uint16_t TRACK_565 = 0x{TRACK_565:04X};
constexpr uint16_t LEVEL_565 = 0x{LEVEL_565:04X};

}}  // namespace mode_b
"""
