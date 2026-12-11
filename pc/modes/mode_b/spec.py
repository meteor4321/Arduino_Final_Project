"""Mode B：參數化音浪的資料格式與整數波形。

電腦只送流動相位與三層振幅（8 B），韌體與電腦預覽用同一套整數運算逐像素算出波形，
取代原本「3 層 × 48 點＋線性插值」：

    wave_k(x) = (0.75·sin(2π·f_k·x + p + 1.4k) + 0.25·sin(4π·x − 0.5·(p + 1.4k) + k)) · env(x)
    y = CENTER_Y − clip(wave_k(x) · amp_k, −AMPLITUDE, AMPLITUDE)

其中 f_k = 1.5 + 0.5k、env(x) = sin(πx)^0.8、x = i / (SEGMENTS − 1)，p 在 0～4π 循環。
浮點只用在這裡預先算好的表格（正弦表、包絡表、相位常數、反鋸齒色表），每幀的繪圖只用整數。

反鋸齒（PERF_MODEB_AA／draw.AA）：Y 座標改用 1/8 像素的定點數（wave_y8），線段上下邊緣的像素
依覆蓋率（8 階）和背景色混色，色表 AA_565 在這裡預先算好。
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

# 反鋸齒：Y 座標的小數位元數（3 ＝ 1/8 像素）與覆蓋率階數
AA_BITS = 3
AA_LEVELS = 1 << AA_BITS

# 方案 9（逐欄合成）：覆蓋率 c/8 換成 blend565 的混色比例（0～255），和實際的下層顏色混色
AA_ALPHA = tuple((c * 255 + AA_LEVELS // 2) // AA_LEVELS for c in range(AA_LEVELS + 1))

# 方案 9：同一欄兩段要寫的列，中間沒變色的列不超過這個數就合併成一次寫入。
# 多寫幾個像素比多一次寫入便宜；2026-12-11 用合成音樂掃描 0/4/8/16/32，假設每次寫入 5～10 µs、
# 40 MHz 時 16 都是最低或並列最低（見 docs/PERF_PLAN.md 方案 9）。
COLUMN_GAP = 16

# AA_565[k][c]：第 k 層顏色以 c/8 的覆蓋率和背景混色（c＝0 是背景，c＝8 是原色）
AA_565 = tuple(
    tuple(
        rgb565(tuple(
            bg + (fg - bg) * c / AA_LEVELS
            for bg, fg in zip(cfg.BACKGROUND_RGB, color)
        ))
        for c in range(AA_LEVELS + 1)
    )
    for color in cfg.WAVE_COLORS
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


def wave_offset(phase, amp, k, i, frac_bits):
    """第 k 層音浪在第 i 個像素離中心線的位移，單位 1/2^frac_bits 像素（向上為正）。"""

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

    # 位移：Q14 × 振幅（1/256 像素）
    offset = round_shift(w * amp, 22 - frac_bits)

    limit = AMPLITUDE << frac_bits

    return min(max(offset, -limit), limit)


def wave_y(phase, amp, k, i):
    """第 k 層音浪在第 i 個像素的 Y 座標（整數像素）。phase、amp 是 payload 解出的整數。"""

    return CENTER_Y - wave_offset(phase, amp, k, i, 0)


def wave_y8(phase, amp, k, i):
    """反鋸齒用：Y 座標，單位 1/8 像素。"""

    return (CENTER_Y << AA_BITS) - wave_offset(phase, amp, k, i, AA_BITS)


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

    aa_alpha = ", ".join(str(v) for v in AA_ALPHA)

    aa_rows = ",\n".join(
        "    {" + ", ".join(f"0x{c:04X}" for c in row) + "}"
        for row in AA_565
    )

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

constexpr int AA_BITS = {AA_BITS};
constexpr int AA_LEVELS = {AA_LEVELS};

static const uint16_t AA_565[LAYERS][AA_LEVELS + 1] = {{
{aa_rows}
}};

constexpr uint8_t AA_ALPHA[AA_LEVELS + 1] = {{{aa_alpha}}};
constexpr int COLUMN_GAP = {COLUMN_GAP};

}}  // namespace mode_b
"""
