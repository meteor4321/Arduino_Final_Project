"""模式 B 的參數（範本）。改了任何一項後執行 python -m pc.gen_headers 並重新燒錄韌體。"""

LEVEL_MIN_DB = -60.0  # 音量條為零的 RMS（dBFS）
LEVEL_MAX_DB = -10.0  # 音量條滿格的 RMS（dBFS）
ATTACK_SECONDS = 0.03  # 上升平滑時間常數（秒）
RELEASE_SECONDS = 0.25  # 下降平滑時間常數（秒）

BACKGROUND_RGB = (0x03, 0x06, 0x09)
TRACK_RGB = (0x14, 0x1E, 0x28)  # 音量條底槽
LEVEL_RGB = (0x30, 0xD0, 0xF0)  # 音量條
