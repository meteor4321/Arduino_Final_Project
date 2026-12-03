"""柱狀頻譜模式（bars）的參數。改了任何一項後執行 python -m pc.gen_headers 並重新燒錄韌體。

FFT 視窗長度等共用設定在 pc/config.py。
"""

import colorsys

from ...config import FFT_SIZE  # noqa: F401  頻譜計算沿用共用的視窗長度


# 頻譜分析：Hz 是頻率，數值越低代表越低沉的聲音。
BAND_COUNT = 16  # 柱子數量；修改後執行 python -m pc.gen_headers。
BASS_EDGES_HZ = (25, 60, 100, 160, 320)  # 低頻各柱的分界（Hz），必須遞增；5 個分界產生 4 根柱。
MIN_HZ = BASS_EDGES_HZ[0]  # 最低顯示頻率，也是測試音下限；由低頻第一個分界決定。
MAX_HZ = 16000  # 最高分析頻率（Hz）；其餘柱子從最後一個低頻分界到此值按對數分配，實際不超過取樣率的一半。

# 柱高與更新速度。
MIN_DB = -55  # 柱高為零的音量門檻（dB）；調得更負可顯示更小的聲音。
MAX_DB = -30  # 柱高滿格的音量（dB）；調得更負會更容易滿格，須大於 MIN_DB。
MAX_HEIGHT_RATIO = 0.95  # 滿格柱高占圖表高度的比例（0～1）；越大柱子越高。
ATTACK_SECONDS = 0.02  # 柱子升高的平滑時間常數（秒）；越小上升越快，需大於 0。
RELEASE_SECONDS = 0.16  # 柱子降低的平滑時間常數（秒）；越大下降越慢，需大於 0。

# 峰值亮色：時間常數約經過 3 倍時間後完成 95% 的漸變；需大於 0。
PEAK_ATTACK_SECONDS = 0.06  # 新峰值漸白時間（秒）；
PEAK_FADE_SECONDS = 0.3  # 舊峰值恢復原色的時間（秒）；越大顏色保留越久。

# 柱子外觀。
BAR_GAP_PX = 2  # 相鄰柱子間隙（像素，>= 0）

# 柱子下降後留下的彩色殘影。
TRAIL_HOLD_SECONDS = 0.3  # 殘影的原高度停留時間（秒，>= 0）
TRAIL_RELEASE_SECONDS = 1  # 停留結束後的下降時間常數（秒，> 0）；越大殘影下降越慢。
TRAIL_OPACITY = 0.65  # 殘影最大不透明度（0～1）；0 看不見，1 最濃。
TRAIL_FADE_POWER = 0.7  # 殘影垂直漸層的次方（> 0）；越大上半部越透明，越小整段越明顯。

# 顏色使用 (紅, 綠, 藍)，每個通道介於 0～255；0x10 等寫法是十六進位。
BACKGROUND_RGB = (0x03, 0x06, 0x09)  # 暗色圖表背景；三個通道一起調大會更亮。
PEAK_RGB = (255, 255, 255)  # 峰值目標色；最強頻帶的柱子會從原色漸變到這個顏色。
# 各柱由低頻紅色 → 橙、黃、綠、青、藍 → 高頻紫色。
# 下方 HSV 的 0.78 是終點色相（0～1），0.8 是飽和度（越小越灰），0.95 是亮度（越小越暗）。
BAR_COLORS = tuple(
    tuple(round(channel * 255) for channel in colorsys.hsv_to_rgb(
        (index / max(1, BAND_COUNT - 1)) * 0.78, 0.8, 0.95
    ))
    for index in range(BAND_COUNT)
)
