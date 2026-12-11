"""兩種模式共用的設定：音訊擷取、更新頻率、序列埠與 TFT 螢幕。

只放兩種模式都會用到的值。模式自己的參數（頻帶、顏色、平滑時間等）放在
pc/modes/<模式>/config.py，不要加在這裡。改了這個檔案後執行 python -m pc.gen_headers。
"""

# ── 音訊 ──
FFT_SIZE = 4096  # 每次分析的樣本數（音訊視窗長度）；48 kHz 下約 85 ms。
HOP_SIZE = 256  # 每批新音訊的樣本數；每收到一批就更新一次視窗。需介於 1 和 FFT_SIZE 之間。256 約 5.3 ms，讓每秒 100 幀都有新音訊（2026-12-11 實測選定）。
SILENCE_TIMEOUT_S = 0.25  # 超過這段時間沒有新音訊，就把視窗清零、視為靜音。
TONE_AMPLITUDE = 0.1  # --tone 測試音的振幅（0～1）。

# ── 更新 ──
REFRESH_MS = 10  # 電腦端計算與送封包的間隔（毫秒）；10 約為每秒 100 幀（2026-12-11 實測選定，需要預設的 --paced）。

# ── 序列埠 ──
SERIAL_BAUD = 115200
SIGNAL_TIMEOUT_MS = 500  # ESP32 超過這段時間沒收到目前模式的封包，就重畫空白畫面。
MODE_REPORT_INTERVAL_MS = 1000  # ESP32 定期回報目前模式的間隔，讓晚啟動的電腦程式也能同步。

# ── TFT（ILI9341 240×320，setRotation(1) 橫向 → 320×240）──
SCREEN_ROTATION = 1
SCREEN_W = 320
SCREEN_H = 240

# ── ESP32 腳位（接線見 docs/TFT_WIRING.md）──
PIN_TFT_CS = 27
PIN_TFT_DC = 26
PIN_TFT_RST = 25
PIN_TFT_BL = 32  # 背光：韌體開機時輸出高電位；BL 改接 3.3V 時這支腳不影響。
PIN_MODE_BUTTON = 33  # 模式切換按鈕：一端接 GPIO33，另一端接 GND（使用內建上拉）。
BUTTON_DEBOUNCE_MS = 30
