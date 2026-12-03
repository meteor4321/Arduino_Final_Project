# 音樂頻譜專案

音樂在 Windows 電腦播放。AudioShare 將電腦的聲音送到 POCO F7 Ultra，由手機內建喇叭外放。Python 就地擷取同一份音訊並計算頻譜，再經 USB 序列埠把各頻帶的強度送到 ESP32 NodeMCU-32S，由 ESP32 在 SPI TFT 上畫出頻譜。韌體也透過同一個序列埠上傳。

## 系統架構

```mermaid
flowchart TD
    PC["Windows 播放音樂"] --> Out["CABLE Input"]
    Out -->|"WASAPI loopback"| Share["AudioShare"]
    Share -->|"USB（ADB）"| Speaker["POCO F7 Ultra 內建喇叭"]
    Out -->|"VB-CABLE"| In["CABLE Output"]
    In -->|"PCM 音訊"| Python["Python 頻譜分析"]
    Python -->|"USB 序列埠"| ESP32["ESP32 NodeMCU-32S"]
    ESP32 -->|"SPI"| TFT["TFT（ST7789，240×320）"]
```

手機和 ESP32 各用一條資料線接到電腦。AudioShare 透過 ADB 傳送播放音訊，ESP32 則透過 USB 序列埠接收頻帶強度。

## Windows 音訊擷取

1. 安裝 [VB-CABLE](https://vb-audio.com/Cable/)，確認 Windows 出現播放裝置 `CABLE Input` 和錄音裝置 `CABLE Output`。本機安裝包可放在 `VBCABLE_Driver_Pack46/`，不納入 Git。
2. 將 Windows 預設播放裝置設為 `CABLE Input`，並確認音樂播放器或瀏覽器也輸出到這個裝置。如果先前在音量混音程式裡指定過個別應用程式的輸出，請一併檢查。
3. 在手機開啟 USB 偵錯，接上資料線，解鎖並允許這台電腦偵錯。開啟 `audioshare-2.2.2-win/audioshare.exe`，選擇手機並連線，再在電腦播放測試音，確認手機喇叭有聲。AudioShare 內附 ADB 與 Android 端程式。 [AudioShare 官方說明](https://github.com/ysbing/AudioShare/blob/main/docs/README.zh-CN.md)
4. 確認 `CABLE Output` 有輸入，再執行下列指令測試 Python 擷取與頻譜預覽。兩支測試程式都會尋找 `CABLE Output`。如果有多個同名裝置，可用 `--list` 查索引，再用 `--device` 指定。

   ```powershell
   python -m pip install sounddevice numpy pyserial
   python test_vb_cable.py --list
   python test_vb_cable.py
   python test_spectrum_bars.py
   python -m serial.tools.list_ports
   ```

預覽的前四根柱子依序是 25–60、60–100、100–160、160–320 Hz（`test_spectrum_bars.py` 的 `BASS_EDGES_HZ`）。要單獨確認各柱，可在指令後加上 `--tone 40`，再依序改用 80、125、225 Hz。測試音須介於 25 Hz 和 16 kHz 之間。

若只有 Python 收到訊號，先確認 AudioShare 已連線，再檢查電腦播放器的輸出裝置。測試時可暫停其他也輸出到 `CABLE Input` 的應用程式，避免混入測試音。

## 頻譜與序列埠

以下是第一版的實作規格。取樣率、頻帶數與更新率可依實測調整。若修改頻帶數，電腦端與韌體須一起更新。

| 項目 | 初始設定 |
| --- | --- |
| Python 音訊輸入 | `sounddevice.InputStream` 選 `CABLE Output`，優先以 48 kHz 雙聲道、`float32` 讀取。若裝置需用其他取樣率，按實際值計算 FFT 頻率。 |
| 頻譜 | 每收到 512 個新樣本（`HOP_SIZE`），就對最新 4,096 個樣本（`FFT_SIZE`）套用 Hann 窗做實數 FFT。雙聲道各自計算頻點功率再平均。將功率彙整到 16 個頻帶，25–320 Hz 指定四帶（分界 25、60、100、160、320 Hz），其餘 12 帶從 320 Hz 到 16 kHz 採對數切分，上限不超過實際取樣率的一半。 |
| 強度 | 以固定的分貝範圍換算到 0–255，依低頻到高頻排列。電腦預覽目前以 -55 dB 為柱高零點、-30 dB 為滿格（`MIN_DB`、`MAX_DB`），序列埠輸出可沿用同一範圍。靜音送全零，FFT 程式可先用 RMS 及固定頻率測試音驗證。 |
| USB 序列埠 | 115200 baud、8N1。每幀一個 52 位元組的二進位封包：同步碼 `A5 5A`、序號 1 B、柱高 16 B、殘影高度 16 B、峰值漸白程度 16 B（皆為 0–255，由低頻到高頻），最後是 CRC-8（多項式 0x07）。預覽每 16 ms 送一幀，約 3.3 KB/s，115200 baud 約可傳 11.5 KB/s。格式定義在 `tft_spec.py`。 |
| ESP32 | 逐位元組尋找同步碼，收滿 52 B 後驗證 CRC，錯誤就丟棄並重新同步。只繪製最新的有效封包，並只重畫數值有變的柱子。若連續 500 ms 未收到有效資料，將柱狀圖清零。 |

舊版規劃的 ASCII 格式（`S,4,20,...`）已改為上述二進位封包，因為除了柱高，還要傳殘影高度與峰值漸白程度，TFT 才能畫出和預覽相同的畫面。

上傳韌體前，先讓 Python 釋放 COM 埠。執行頻譜程式前，關閉 Arduino IDE 的序列監控視窗，避免兩邊同時占用相同埠。

## ESP32 與 TFT

TFT 為 2.4 吋 **ST7789** 模組，解析度 240 × 320（依背板絲印確認），介面為 SPI。板上標示的 `SCL`、`SDA` 是 SPI 的時脈與資料線，不是 I2C。各腳位用途與 CS 能否接 GND 的說明見 [TFT 腳位筆記](docs/TFT_WIRING.md)。

下表是目前採用的接線，GPIO 編號以 NodeMCU-32S 板上標示為準。

| TFT 腳位 | NodeMCU-32S | 用途 |
| --- | --- | --- |
| `GND` | `GND` | 共地 |
| `VCC` | `3V3` | 模組供電；板上有穩壓 IC 也可接 5 V，不確定時接 3.3 V |
| `SCL` | GPIO18 | SPI 時脈（SCK），VSPI 硬體預設腳位，建議不換 |
| `SDA` | GPIO23 | SPI 資料（MOSI），VSPI 硬體預設腳位，建議不換 |
| `RES` / `RESET` | GPIO25 | 硬體重置 |
| `DC` | GPIO26 | 低電位為指令，高電位為像素資料 |
| `CS` | GPIO27 | 晶片選擇，拉低時才接收資料 |
| `BL` / `BLK` | `3V3` 或 GPIO32 | 背光；接 3.3 V 常亮，接 GPIO 可用 PWM 調亮度 |

只繪圖時，SPI 只需由 ESP32 向 TFT 傳資料，不需要 MISO。可在 Arduino IDE 使用 Adafruit ST7735 and ST7789 Library，以 `Adafruit_ST7789` 類別依接線設定腳位，並用 `tft.init(240, 320)` 初始化。先測純色與文字，再檢查方向、色序、反相與畫面邊界，確認有效寬高和是否需要調整偏移。

## 開發與驗收

先確認手機外放和 Python 頻譜預覽都收到測試音，再驗證序列埠收包和 TFT 繪圖。48 kHz 下，FFT 的 4,096 個樣本涵蓋約 85 ms，每 512 個樣本（約 10.7 ms）更新一次。要量實際的聲畫時間差，可在電腦播放短促測試音，用另一支手機同時錄下外放聲音和畫面，記錄畫面是早到還是晚到。先量 Python 預覽，TFT 接上後再用同樣方式重測。測試狀態與通過條件見 [PROGRESS.md](docs/PROGRESS.md)。

## 參考資料

- [AudioShare 官方說明](https://github.com/ysbing/AudioShare/blob/main/docs/README.zh-CN.md) · [ADB 與 USB 偵錯](https://developer.android.com/tools/adb)
- [VB-Audio VB-CABLE](https://vb-audio.com/Cable/) · [Windows 應用程式音訊輸出設定](https://support.microsoft.com/en-us/windows/hardware/audio/fix-app-audio-not-working-while-system-sounds-work-in-windows) · [python-sounddevice 使用文件](https://python-sounddevice.readthedocs.io/)
- [Ai-Thinker NodeMCU-32S 規格書](https://robu-prod-media.s3.ap-south-1.amazonaws.com/uploads/2019/12/Ai-Thinker-NodeMCU-32S-ESP32-Development-Board.pdf) · [Adafruit ST7735／ST7789 測試範例](https://github.com/adafruit/Adafruit-ST7735-Library/blob/master/examples/graphicstest/graphicstest.ino)


## TFT 忠實預覽

`test_spectrum_bars.py` 會開一個模擬 ST7789 的視窗：畫面固定為橫向 320×240（`setRotation(1)`），以 RGB565 色彩、整數倍最近鄰放大顯示，只使用 TFT 實際會用的繪圖指令（`fillScreen`、`fillRect`、`drawFastHLine`、`drawPixel`）。每一幀都先編成要送給 ESP32 的封包，再解碼交給與韌體相同的繪圖函式，所以預覽看到的就是 TFT 收到同一個封包後應該畫出的像素。

```powershell
python -m pip install -r requirements.txt

# 即時音訊（CABLE Output），預設放大 3 倍
python test_spectrum_bars.py

# 定頻測試、改放大倍率
python test_spectrum_bars.py --tone 1000 --scale 4

# 同時把同一份封包送到 ESP32（先燒錄 firmware/spectrum_tft）
python test_spectrum_bars.py --serial COM5
```

畫面內容沿用現有參數：柱高與平滑（`MIN_DB`、`MAX_DB`、`ATTACK_SECONDS`、`RELEASE_SECONDS`）、最強頻帶漸白（`PEAK_*`）、殘影（`TRAIL_*`）、柱距（`BAR_GAP_PX`）、滿格比例（`MAX_HEIGHT_RATIO`）與配色（`BACKGROUND_RGB`、`PEAK_RGB`、`BAR_COLORS`）。殘影在 TFT 上以 12 段色階矩形近似原本的垂直漸層。玻璃、Bloom、光暈與 3D 地面倒影 TFT 無法實現，因此不放進 TFT 版本；舊的三代預覽移到 [archive/](archive/README.md) 保留。

預覽與韌體共用同一份規格：

- `tft_spec.py`：版面、RGB565 色表、殘影色階、3×5 點陣字型、頻率標籤與封包格式，是唯一的規格來源。
- `tft_draw.py`：電腦端的繪圖函式與 RGB565 畫布模擬。
- `firmware/spectrum_tft/spectrum_draw.h`：與 `tft_draw.py` 逐行對應的 C++ 版本，可直接用於 `Adafruit_ST7789` 或 `TFT_eSPI`。
- `firmware/spectrum_tft/tft_spec.h`：由 `python tft_spec.py` 產生。修改上述參數後要重新執行，預覽啟動時若發現標頭檔過期會提醒。

面板本身的伽瑪、視角與背光會讓實機顏色略有差異，但每個像素的 RGB565 數值與預覽相同。

## 燒錄韌體（PlatformIO）

專案根目錄的 `platformio.ini` 已設定好，原始碼留在 `firmware/spectrum_tft/`，不需要另外建立專案。

1. 在 VS Code 用「檔案 → 開啟資料夾」開啟專案根目錄 `D:\Arduino_Final-Project`（要開含 `platformio.ini` 的這一層）。
2. PlatformIO 偵測到專案後，會自動下載 ESP32 平台與 Adafruit 函式庫，第一次需要幾分鐘。
3. 下載完成後，按狀態列的 ✓（Build）編譯，→（Upload）燒錄。上傳前先關掉 Python 預覽與序列埠監看視窗，避免 COM 埠被占用。

改了 `test_spectrum_bars.py` 的顏色、殘影或柱高參數後，先執行 `python tft_spec.py` 重新產生 `tft_spec.h`，再重新燒錄。

## 檔案配置

| 路徑 | 用途 |
| --- | --- |
| `test_spectrum_bars.py` | 主程式。擷取 CABLE Output 音訊，做 FFT、16 頻帶、平滑、峰值漸白與殘影計算，所有可調參數都在檔案開頭；執行後開啟 TFT 預覽。 |
| `test_vb_cable.py` | 列出 VB-CABLE 裝置並顯示 RMS／峰值，用來確認有收到聲音；主程式也匯入其中的裝置搜尋函式，必須保留。 |
| `tft_spec.py` | TFT 規格的唯一來源：版面、RGB565 色表、殘影色階、點陣字型、頻率標籤與序列埠封包格式。直接執行會產生韌體用的 `tft_spec.h`。 |
| `tft_draw.py` | 電腦端的繪圖函式與 RGB565 畫面模擬，和韌體的 `spectrum_draw.h` 逐行對應。 |
| `tft_preview.py` | 預覽視窗：把每幀編成封包、解碼後畫出，並可用 `--serial` 同時送給 ESP32。 |
| `requirements.txt` | 預覽需要的 Python 套件（numpy、sounddevice、pyserial）。 |
| `platformio.ini` | PlatformIO 設定：NodeMCU-32S、Arduino 框架、Adafruit ST7789 函式庫。 |
| `firmware/spectrum_tft/spectrum_tft.ino` | 韌體主程式：初始化 TFT、接收序列埠封包、500 ms 沒資料就歸零。 |
| `firmware/spectrum_tft/spectrum_draw.h` | 韌體繪圖與封包解析，和 `tft_draw.py` 對應。 |
| `firmware/spectrum_tft/tft_spec.h` | 由 `tft_spec.py` 自動產生的常數與色表，不要手動修改。 |
| `docs/PARAMETERS.md` | 各參數的意義與調整建議。 |
| `docs/PROGRESS.md` | 開發進度與驗收條件。 |
| `docs/TFT_WIRING.md` | ST7789 與 ESP32 的腳位筆記。 |
| `assets/AudioShare-Architecture.jpg` | 系統架構圖。 |
| `archive/` | 封存的舊預覽（Three.js 玻璃、ModernGL、Tkinter）、其參數與套件清單，以及舊的 scrcpy 音訊腳本，說明見 [archive/README.md](archive/README.md)。 |
| `audioshare-2.2.2-win/` | AudioShare，把電腦聲音送到手機喇叭外放；不納入 Git。 |
| `VBCABLE_Driver_Pack46/` | VB-CABLE 驅動安裝包，重灌時使用；不納入 Git。 |
| `.venv/` | 專案的 Python 虛擬環境；不納入 Git。 |
| `.pio/`、`.vscode/` | PlatformIO 編譯時自動產生；不納入 Git。 |
