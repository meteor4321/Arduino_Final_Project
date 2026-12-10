
"""Mode B：多層流動音浪設定。"""

# 音浪數量與取樣點數
LAYERS = 3
POINT_COUNT = 48

# 音訊頻率範圍
BANDS_HZ = (
    (25, 250),
    (250, 2000),
    (2000, 12000),
)

# 音訊靈敏度
GAIN = 2.8

# 音浪平滑時間（秒）
ATTACK_SECONDS = 0.065
RELEASE_SECONDS = 0.24

# 動畫參數
BASE_AMPLITUDE = 8
MAX_AMPLITUDE = 88
BASE_SPEED = 2.0
SPEED_GAIN = 2.5

# 畫面位置
WAVE_X = 16
CENTER_Y = 120
AMPLITUDE = 100
X_STEP = 6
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
