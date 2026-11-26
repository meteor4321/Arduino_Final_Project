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
    ESP32 -->|"SPI"| TFT["TFT（ST7735S）"]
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

預覽的前四根柱子依序是 60–100、100–150、150–220、220–320 Hz。要單獨確認各柱，可在指令後加上 `--tone 80`，再依序改用 125、180、265 Hz。

若只有 Python 收到訊號，先確認 AudioShare 已連線，再檢查電腦播放器的輸出裝置。測試時可暫停其他也輸出到 `CABLE Input` 的應用程式，避免混入測試音。

## 頻譜與序列埠

以下是第一版的實作規格。取樣率、頻帶數與更新率可依實測調整。若修改頻帶數，電腦端與韌體須一起更新。

| 項目 | 初始設定 |
| --- | --- |
| Python 音訊輸入 | `sounddevice.InputStream` 選 `CABLE Output`，優先以 48 kHz 雙聲道、`float32` 讀取。若裝置需用其他取樣率，按實際值計算 FFT 頻率。 |
| 頻譜 | 對最新 2,048 個樣本套用 Hann 窗，做實數 FFT。雙聲道可先各自計算頻點功率再平均。將功率彙整到 16 個頻帶，60–320 Hz 指定四帶，其餘 12 帶從 320 Hz 到 16 kHz 採對數切分，上限不超過實際取樣率的一半。 |
| 強度 | 以固定的分貝範圍換算到 0–255，依低頻到高頻排列。靜音送全零，FFT 程式可先用 RMS 及固定頻率測試音驗證。 |
| USB 序列埠 | 115200 baud、8N1。每行是 ASCII 字母 `S` 加 16 個逗號分隔的整數，以 LF（`\n`）結束，每秒先送約 30 行。 |
| ESP32 | 每收到一整行，檢查前綴、欄位數和 0–255 範圍。只繪製最新的有效資料，更新有變化的柱狀區域。若連續 500 ms 未收到有效資料，將柱狀圖清零。 |

序列埠範例中的 16 個值對應由低到高的頻帶，換行符號不寫成可見的反斜線與字母。

```text
S,4,20,45,90,128,150,180,210,240,255,180,120,80,40,20,5
```

上傳韌體前，先讓 Python 釋放 COM 埠。執行頻譜程式前，關閉 Arduino IDE 的序列監控視窗，避免兩邊同時占用相同埠。

## ESP32 與 TFT

TFT 控制器已確認為 **ST7735S**，介面為 SPI。[ST7735S 資料表](https://cdn.sparkfun.com/assets/9/0/2/5/8/ST7735S_v1.1.pdf) 顯示，控制器的顯示記憶體為 132 × 162。先前記錄的 240 × 320 與此規格不符，面板的有效解析度須以模組規格或實測確認。接線前請核對模組腳位、供電與背光額定值。

下表是 **3.3 V SPI 模組的候選接線**，GPIO 編號以 NodeMCU-32S 板上標示為準。

| TFT 腳位常見標示 | NodeMCU-32S | 用途 |
| --- | --- | --- |
| `GND` | `GND` | 共地 |
| `VCC` | `3V3` | 模組規格允許 3.3 V 供電時使用 |
| `SCK` / `SCL` / `CLK` | GPIO18 | SPI 時脈 |
| `MOSI` / `SDA` / `DIN` | GPIO23 | SPI 資料，部分模組以 SDA 標示 |
| `CS` | GPIO27 | 晶片選擇，無引出腳位時按模組規格設定 |
| `DC` / `A0` | GPIO26 | 選擇資料或指令 |
| `RST` / `RES` | GPIO25 | 顯示器重置 |
| `BL` / `BLK` / `LED` | 依模組規格 | 先確認是背光供電還是控制腳，以及是否已有電阻或驅動電路 |

只繪圖時，SPI 通常只需由 ESP32 向 TFT 傳資料。可在 Arduino IDE 使用 Adafruit ST7735 and ST7789 Library 的 ST7735 範例，依接線設定腳位，並依模組規格選擇對應的 `initR(...)` 初始化設定。先測純色與文字，再檢查方向、色序、反相與畫面邊界，確認有效寬高和是否需要調整偏移。

## 開發與驗收

先確認手機外放和 Python 頻譜預覽都收到測試音，再驗證序列埠收包和 TFT 繪圖。48 kHz 下，2,048 個樣本涵蓋約 43 ms。要量實際的聲畫時間差，可在電腦播放短促測試音，用另一支手機同時錄下外放聲音和畫面，記錄畫面是早到還是晚到。先量 Python 預覽，TFT 接上後再用同樣方式重測。測試狀態與通過條件見 [PROGRESS.md](docs/PROGRESS.md)。

## 參考資料

- [AudioShare 官方說明](https://github.com/ysbing/AudioShare/blob/main/docs/README.zh-CN.md) · [ADB 與 USB 偵錯](https://developer.android.com/tools/adb)
- [VB-Audio VB-CABLE](https://vb-audio.com/Cable/) · [Windows 應用程式音訊輸出設定](https://support.microsoft.com/en-us/windows/hardware/audio/fix-app-audio-not-working-while-system-sounds-work-in-windows) · [python-sounddevice 使用文件](https://python-sounddevice.readthedocs.io/)
- [Ai-Thinker NodeMCU-32S 規格書](https://robu-prod-media.s3.ap-south-1.amazonaws.com/uploads/2019/12/Ai-Thinker-NodeMCU-32S-ESP32-Development-Board.pdf) · [Adafruit ST7735 測試範例](https://github.com/adafruit/Adafruit-ST7735-Library/blob/master/examples/graphicstest/graphicstest.ino)


## 本機頻譜預覽（GPU）

`test_spectrum_bars.py` 預設在 Qt 桌面視窗內使用 Three.js 的物理透射材質，與網頁預覽共用 `glass-prototype/scene.js`。FFT、柱高平滑、峰值漸白與殘影仍由 Python 計算，透過本機 IPC 傳送 16 頻帶狀態。啟動後不需要外部瀏覽器，也不連外載入材質或套件。
安裝預覽依賴（使用專案虛擬環境）：

```powershell
uv pip install --python .\.venv\Scripts\python.exe -r requirements-preview.txt
npm --prefix glass-prototype ci
```

```powershell
# 即時音訊，預設 GPU；可搭配 --device 指定裝置
.\.venv\Scripts\python.exe test_spectrum_bars.py

# 定頻測試
.\.venv\Scripts\python.exe test_spectrum_bars.py --tone 1000

# 舊 ModernGL 材質比較
.\.venv\Scripts\python.exe test_spectrum_bars.py --renderer moderngl

# 保留的 CPU 預覽
.\.venv\Scripts\python.exe test_spectrum_bars.py --renderer cpu
```

畫面右上顯示 FPS。拖曳可旋轉視角、滾輪可縮放；下方按鈕可切換正面／斜側、暫停畫面及開啟折射格線。GPU 與 CPU 預覽共用音訊、柱高及殘影的時間參數。

### 主柱玻璃效果

桌面與[網頁材質預覽](glass-prototype/README.md)使用同一份場景程式、sRGB 頻帶配色及材質預設。網頁採模擬訊號，桌面採 CABLE Output 的真實音訊，兩邊都包含倒角玻璃、程序化攝影棚反射、體積透色、色散及 HDR Bloom。預設從右側俯視，地面只畫一層半透明主柱色殘像，位於 XZ 平面，與沿 +Y 生長的主柱垂直 90°，隨柱高朝前伸縮；邊界柔化並朝末端淡出，不重複投影玻璃反光與垂直拖尾。`GLASS_FLOOR_LENGTH` 控制倒影長度倍率。

殘影放在玻璃後方，保留原本的保持時間及下降速度；`GLASS_TRAIL_GAIN` 可獨立提高亮度。垂直殘影可被玻璃折射，地面只保留單層主柱色殘像。`GLASS_BEVEL` 預設為柱寬的 3.5%，避免寬框遮住主柱。

`test_spectrum_bars.py` 的玻璃參數均附中文註解，調整後重新啟動。完整說明見[參數說明](docs/PARAMETERS.md#主柱玻璃材質本機預覽)。`BAR_GLASS_ENABLED = False` 可回到原本的 ModernGL 實心柱；`--renderer moderngl` 保留手寫近似材質供比較，CPU 保留早期簡化材質。這兩種舊模式不代表共用 Three.js 材質的外觀。

PySide6 僅安裝於專案虛擬環境。內部資產伺服器只綁定 `127.0.0.1` 的隨機連接埠，視窗結束時一併停止；瀏覽資料使用記憶體 profile。
## 檔案配置

- `test_spectrum_bars.py`：本機頻譜預覽入口。
- `spectrum_webgl.py`：Qt 桌面視窗、本機資產服務及即時音訊狀態橋接。
- `glass-prototype/scene.js`：桌面與網頁共用的玻璃材質、攝影機、殘影、朝前伸縮的地面投影與 HDR Bloom。
- `spectrum_gpu.py`：保留的 ModernGL 視窗與實心繪圖。
- `spectrum_glass.py`：保留的 ModernGL 手寫近似玻璃，供舊版比較。
- `test_vb_cable.py`：VB-CABLE 裝置列舉、RMS／峰值診斷；頻譜預覽也會匯入其中的 `cable_inputs` 與 `input_format`，因此需要保留。
- `requirements-preview.txt`：預覽所需套件。
- [docs/PROGRESS.md](docs/PROGRESS.md)：開發進度與驗收條件。
- [docs/PARAMETERS.md](docs/PARAMETERS.md)：參數調校說明。
- [docs/Keywords.txt](docs/Keywords.txt)：視覺效果發想。
- `assets/`：架構圖與預覽圖片。
- `scripts/legacy/start-scrcpy-audio.bat`：舊 scrcpy 音訊路徑，保留供比較；目前流程使用 AudioShare。
- `audioshare-2.2.2-win/`、`VBCABLE_Driver_Pack46/`：本機第三方工具與驅動安裝包，由 `.gitignore` 排除，上傳儲存庫不包含這些軟體。
- `.venv/`、`__pycache__/`：本機 Python 環境與執行快取。
