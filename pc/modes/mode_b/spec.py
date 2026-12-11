"""Mode B：參數化音浪的資料格式與整數波形。

電腦只送流動相位與三層振幅（8 B），韌體與電腦預覽用同一套整數運算逐像素算出波形，
取代原本「3 層 × 48 點＋線性插值」：

    wave_k(x) = (0.75·sin(2π·f_k·x + p + 1.4k) + 0.25·sin(4π·x − 0.5·(p + 1.4k) + k)) · env(x)
    y = CENTER_Y − clip(wave_k(x) · amp_k, −AMPLITUDE, AMPLITUDE)

其中 f_k = 1.5 + 0.5k、env(x) = sin(πx)^0.8、x = i / (SEGMENTS − 1)，p 在 0～4π 循環。
浮點只用在這裡預先算好的表格（正弦表、包絡表、相位常數），每幀的繪圖只用整數。
"""

import math

from ...gfx import rgb565
from . import config as cfg


LAYERS = cfg.LAYERS

WAVE_X = cfg.WAVE_X
CENTER_Y = cfg.CENTER_Y
AMPLITUDE = cfg.AMPLITUDE
LINE_WIDTH = cfg.LINE_WIDTH

# 每個像素一個繪圖區段
SUB_STEP = 1
SEGMENTS = cfg.WAVE_WIDTH

# payload：相位（uint16，0～65535 對應 0～4π）＋每層振幅（uint16，單位 1/256 像素），little-endian
PAYLOAD_SIZE = 2 + 2 * LAYERS

# 角度單位：65536 ＝ 一圈（2π）
TURN = 65536

# 正弦表：1024 點，Q14（16384 ＝ 1.0）
SIN_SIZE = 1024
SIN_TABLE = tuple(
    round(math.sin(2.0 * math.pi * n / SIN_SIZE) * 16384)
    for n in range(SIN_SIZE)
)

# 包絡表：每個像素一個值，Q14；兩端收束、中心起伏
ENV_TABLE = tuple(
    round(math.sin(math.pi * i / (SEGMENTS - 1)) ** 0.8 * 16384)
    for i in range(SEGMENTS)
)

# 各層的相位常數（角度單位）：第一項 +1.4k，第二項 −0.7k + k ＝ +0.3k
PHASE1 = tuple(round(1.4 * k / (2.0 * math.pi) * TURN) % TURN for k in range(LAYERS))
PHASE2 = tuple(round(0.3 * k / (2.0 * math.pi) * TURN) % TURN for k in range(LAYERS))

BG_565 = rgb565(cfg.BACKGROUND_RGB)
GRID_565 = rgb565(cfg.GRID_RGB)

WAVE_565 = tuple(
    rgb565(c)
    for c in cfg.WAVE_COLORS
)


def encode_payload(phase, amplitudes):
    """phase：弧度（0～4π 循環）；amplitudes：每層振幅（像素）。"""

    p = round(phase / (4.0 * math.pi) * TURN) % TURN

    data = [p & 0xFF, p >> 8]

    for amp in amplitudes:
        a = min(max(round(float(amp) * 256), 0), 65535)
        data += [a & 0xFF, a >> 8]

    return bytes(data)


def decode_payload(payload):

    phase = payload[0] | (payload[1] << 8)

    amps = [
        payload[2 + 2 * k] | (payload[3 + 2 * k] << 8)
        for k in range(LAYERS)
    ]

    return phase, amps


def round_shift(value, bits):
    """四捨五入的右移；負數先取絕對值，避免負數除法在 Python 與 C++ 不一致。"""

    half = 1 << (bits - 1)

    if value >= 0:
        return (value + half) >> bits

    return -((-value + half) >> bits)


def sin_q14(angle):
    """angle：0～65535（一圈），回傳 Q14 正弦值。"""

    return SIN_TABLE[((angle + 32) >> 6) & (SIN_SIZE - 1)]


def wave_y(phase, amp, k, i):
    """第 k 層音浪在第 i 個像素的 Y 座標。phase、amp 是 payload 解出的整數。"""

    a1 = (
        ((3 + k) * i * 32768 + (SEGMENTS - 1) // 2) // (SEGMENTS - 1)
        + 2 * phase
        + PHASE1[k]
    ) & 0xFFFF

    a2 = (
        (i * 131072 + (SEGMENTS - 1) // 2) // (SEGMENTS - 1)
        - phase
        + PHASE2[k]
    ) & 0xFFFF

    # 4 × 波形，Q14
    s = 3 * sin_q14(a1) + sin_q14(a2)

    # 波形 × 包絡，Q14
    w = round_shift(s * ENV_TABLE[i], 16)

    # 位移（像素）：Q14 × 振幅（1/256 像素）
    offset = round_shift(w * amp, 22)

    offset = min(max(offset, -AMPLITUDE), AMPLITUDE)

    return CENTER_Y - offset


def header_text():

    colors = ", ".join(
        f"0x{c:04X}"
        for c in WAVE_565
    )

    def table(values, per_line=16):
        lines = []
        for n in range(0, len(values), per_line):
            lines.append("    " + ", ".join(str(v) for v in values[n:n + per_line]) + ",")
        return "\n".join(lines)

    phase1 = ", ".join(str(v) for v in PHASE1)
    phase2 = ", ".join(str(v) for v in PHASE2)

    return f"""namespace mode_b {{

constexpr int LAYERS = {LAYERS};
constexpr int PAYLOAD_SIZE = {PAYLOAD_SIZE};

constexpr int WAVE_X = {WAVE_X};
constexpr int CENTER_Y = {CENTER_Y};
constexpr int AMPLITUDE = {AMPLITUDE};
constexpr int LINE_WIDTH = {LINE_WIDTH};

constexpr int SUB_STEP = {SUB_STEP};
constexpr int SEGMENTS = {SEGMENTS};

constexpr int SIN_SIZE = {SIN_SIZE};
constexpr uint16_t PHASE1[LAYERS] = {{{phase1}}};
constexpr uint16_t PHASE2[LAYERS] = {{{phase2}}};

static const int16_t SIN_TABLE[SIN_SIZE] = {{
{table(SIN_TABLE)}
}};

static const uint16_t ENV_TABLE[SEGMENTS] = {{
{table(ENV_TABLE)}
}};

constexpr uint16_t BG_565 = 0x{BG_565:04X};
constexpr uint16_t GRID_565 = 0x{GRID_565:04X};

constexpr uint16_t WAVE_565[LAYERS] = {{
    {colors}
}};

}}  // namespace mode_b
"""
