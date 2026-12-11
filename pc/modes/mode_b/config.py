
"""Mode B：多層流動音浪設定。"""

# 音浪數量
LAYERS = 3

# 音訊頻率範圍
BANDS_HZ = (
    (25, 250),
    (250, 2000),
    (2000, 12000),
)

# 自動增益：每個頻段各自追蹤最近的最大與最小音量（dB），
# 再把目前音量換算成 0～1，讓系統音量大小不影響起伏幅度。
SILENCE_DB = -65  # 低於這個音量（dB）視為無聲，不放大雜訊；調得更負可反應更小的聲音。
AGC_ADAPT_DB_PER_S = 7.0  # 最大／最小音量每秒往目前音量靠近幾 dB；越大越快適應新段落，但起伏會變小。
AGC_MIN_SPAN_DB = 10  # 最大與最小音量至少相差幾 dB；越小起伏越誇張，平穩段落也會亂跳。

# 音浪平滑時間（秒）：越小反應越快。
ATTACK_SECONDS = 0.02
RELEASE_SECONDS = 0.15

# 節拍衝擊：低頻音量突然上升時，音浪瞬間放大、流動加快，再逐漸回落。
BEAT_RISE_DB = 4.0  # 低頻比近期平均高出幾 dB 算一次節拍；越小越容易觸發。
BEAT_AVERAGE_SECONDS = 0.3  # 低頻近期平均的時間常數（秒）。
BEAT_COOLDOWN_SECONDS = 0.15  # 兩次節拍之間最短間隔（秒），避免同一個鼓點重複觸發。
BEAT_DECAY_SECONDS = 0.15  # 節拍效果回落的時間常數（秒）；越大衝擊停留越久。
BEAT_AMPLITUDE_GAIN = 0.25  # 節拍瞬間額外放大的振幅比例（0.25 ＝ 放大 25%）。
BEAT_SPEED_GAIN = 6.0  # 節拍瞬間額外增加的流動速度（相位／秒）。

# 動畫參數
BASE_AMPLITUDE = 8
MAX_AMPLITUDE = 70  # 滿音量時的振幅（像素）；預留空間給節拍放大，避免波峰被削平。
BASE_SPEED = 2.0
SPEED_GAIN = 2.5

# 畫面位置
WAVE_X = 16
CENTER_Y = 120
AMPLITUDE = 100
WAVE_WIDTH = 283  # 音浪寬度（像素）；韌體逐像素計算波形，沿用原本 48 點 × 6 像素的寬度
LINE_WIDTH = 1

# 背景與中心線顏色
BACKGROUND_RGB = (3, 6, 16)
GRID_RGB = (18, 30, 45)

# 三層音浪顏色
WAVE_COLORS = (
    (34, 211, 238),
    (100, 120, 255),
    (211, 107, 245),
)
