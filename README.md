# 音樂頻譜專案

音樂在 Windows 電腦播放。AudioShare 將電腦的聲音送到 POCO F7 Ultra，由手機內建喇叭外放。Python 就地擷取同一份音訊並計算畫面資料，再經 USB 序列埠送到 ESP32 NodeMCU-32S，由 ESP32 在 ILI9341 TFT 上畫出來。畫面有兩種模式，用接在 ESP32 的實體按鈕即時切換：柱狀頻譜（`bars`，Alex 負責）和模式 B（`mode_b`，暫定名稱，組員負責）。

**要開始開發，先讀 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)**。裡面有目錄分工、分支與 PR 規則、改參數後要做的事，以及新增或改名模式的步驟。使用 AI 程式助理時，它會讀 [AGENTS.md](AGENTS.md)。

## 系統架構

```mermaid
flowchart TD
    PC["Windows 播放音樂"] --> Out["CABLE Input"]
    Out -->|"WASAPI loopback"| Share["AudioShare"]
    Share -->|"USB（ADB）"| Speaker["POCO F7 Ultra 內建喇叭"]
    Out -->|"VB-CABLE"| In["CABLE Output"]
    In -->|"PCM 音訊"| Python["Python：目前模式的計算"]
    Python -->|"USB 序列埠：模式 + 資料"| ESP32["ESP32 NodeMCU-32S"]
    ESP32 -->|"按鈕切換後回報模式"| Python
    ESP32 -->|"SPI"| TFT["TFT（ILI9341，320×240 橫向）"]
```

所有計算都在電腦上完成，ESP32 只負責收封包、畫圖、讀按鈕。按下按鈕時，ESP32 立刻換成下一個模式的畫面，並回報電腦，電腦就改算新模式的資料。封包格式見 [docs/PROTOCOL.md](docs/PROTOCOL.md)。

## 快速開始

第一次使用前，先照 [docs/DEVELOPMENT.md 的「環境設定」](docs/DEVELOPMENT.md#環境設定) 安裝必要工具。

```powershell
python -m pip install -r requirements.txt

python -m pc --tone 1000          # 用測試音開啟 TFT 預覽（不需要音訊裝置）
python -m pc                      # 即時音訊（CABLE Output）
python -m pc --mode mode_b        # 從模式 B 開始
python -m pc --serial COM9        # 同時送到 ESP32，模式由實體按鈕決定
python tools/check.py             # 開發檢查，push 前必跑
```

預覽視窗模擬 320×240 的 RGB565 畫面並整數倍放大（`--scale`，預設 3），只使用 TFT 實際會用的繪圖指令，畫出的像素和 ESP32 相同。沒有接 ESP32 時，按空白鍵模擬實體按鈕。

## Windows 音訊擷取

1. 安裝 [VB-CABLE](https://vb-audio.com/Cable/)，確認 Windows 出現播放裝置 `CABLE Input` 和錄音裝置 `CABLE Output`。本機安裝包可放在 `VBCABLE_Driver_Pack46/`，不納入 Git。
2. 將 Windows 預設播放裝置設為 `CABLE Input`，並確認音樂播放器或瀏覽器也輸出到這個裝置。如果先前在音量混音程式裡指定過個別應用程式的輸出，請一併檢查。
3. 在手機開啟 USB 偵錯，接上資料線，解鎖並允許這台電腦偵錯。開啟 `audioshare-2.2.2-win/audioshare.exe`，選擇手機並連線，再在電腦播放測試音，確認手機喇叭有聲。AudioShare 內附 ADB 與 Android 端程式。[AudioShare 官方說明](https://github.com/ysbing/AudioShare/blob/main/docs/README.zh-CN.md)
4. 確認 `CABLE Output` 有輸入。如果有多個同名裝置，可用 `--list` 查索引，再用 `--device` 指定。

   ```powershell
   python tools/test_vb_cable.py --list
   python tools/test_vb_cable.py
   python -m serial.tools.list_ports
   ```

柱狀頻譜的前四根柱子依序是 25–60、60–100、100–160、160–320 Hz（`pc/modes/bars/config.py` 的 `BASS_EDGES_HZ`）。要單獨確認各柱，可用 `python -m pc --tone 40`，再依序改用 80、125、225 Hz。

若只有 Python 收到訊號，先確認 AudioShare 已連線，再檢查電腦播放器的輸出裝置。

## ESP32、TFT 與按鈕

接線見 [docs/TFT_WIRING.md](docs/TFT_WIRING.md)：TFT 走硬體 SPI（GPIO18、23），CS／DC／RST 接 GPIO27／26／25，模式按鈕一端接 GPIO33、另一端接 GND。腳位定義在 `pc/config.py`，會產生到韌體的 `generated/common_spec.h`。

### 燒錄韌體（PlatformIO）

1. 在 VS Code 用「檔案 → 開啟資料夾」開啟專案根目錄（含 `platformio.ini` 的那一層）。
2. PlatformIO 會自動下載 ESP32 平台與 Adafruit 函式庫，第一次需要幾分鐘；下載完成前 `#include` 會顯示紅字。
3. 按狀態列的 ✓（Build）編譯、→（Upload）燒錄。上傳前先關掉 `python -m pc --serial` 與序列埠監看視窗，避免 COM 埠被占用。

#### 幀率測試環境

`platformio.ini` 除了預設的 `nodemcu-32s`，還有 `perf5_panel119`（面板 119 Hz）、`perf8_modeb_aa`（Mode B 反鋸齒，電腦端要加 `--aa`）、`perf9_modeb_column`／`perf9b_modeb_column_aa`（Mode B 逐欄合成；2026-12-11 起已是預設，後者另加反鋸齒，電腦端要加 `--aa`）（較早的 `perf0`～`perf4` 已測試完並套用為預設，2026-12-11 移除）。在 VS Code 左側點 PlatformIO 圖示，展開要測的環境，點 Upload 即可燒入。這些環境會在螢幕最上方顯示一行除錯覆蓋層（`fps`、`rx`、`drw`、`gap`、`spi`），待機畫面最下面也會顯示 SPI 時脈。測試時電腦端可加兩個參數：

```powershell
python -m pc --serial COM9 --debug           # 讓 TFT 顯示除錯覆蓋層（任何環境都可以），並每秒印出實際送出幀數
python -m pc --serial COM9 --debug --no-paced   # 改回由預覽視窗計時送封包（預設已是獨立執行緒的固定節奏）
python -m pc --serial COM9 --debug --refresh-ms 16 --hop 512   # 改回舊的送幀頻率（預設已是 10 ms、256，每秒約 100 幀）
```

各環境的內容、欄位意義與測試步驟見 [docs/PERF_PLAN.md](docs/PERF_PLAN.md)。

螢幕已在實機上確認能顯示。第一次燒錄時，用開機的紅綠藍自檢確認色序，再確認柱狀圖方向（低頻在左、柱子由下往上）和電腦預覽一致。開機與待機畫面的內容見 [docs/TFT_WIRING.md](docs/TFT_WIRING.md)。

#### ThingSpeak 除錯數據上傳（選用）

韌體可以透過 WiFi，每 15 秒以上把幀率、每幀繪圖耗時、收幀數、CRC 錯誤數、目前模式、剩餘 heap 與 WiFi 訊號強度上傳到 ThingSpeak。連線與上傳在 ESP32 的另一個核心處理，不會卡住繪圖。使用 ESP32 Arduino 核心內建的 `WiFi`、`HTTPClient`，不需要新增 `lib_deps`。

1. 把 `firmware/src/thingspeak_config.example.h` 複製成同一資料夾的 `thingspeak_config.h`。
2. 填入 WiFi SSID／密碼、Channel ID、Write API Key，依需要調整上傳間隔（不可小於 15000 毫秒）與各數據對應的 field 編號（0＝不上傳）。
3. 照常 Build、Upload，任何環境（含 perf*）都適用。

`thingspeak_config.h` 已列在 `.gitignore`，不會被 commit。沒有這個檔案或 `TS_ENABLE` 設為 0 時，整個模組不會編譯進韌體。開啟 WiFi 後 3.3 V 的瞬間耗電會變大，若出現重開機或螢幕閃爍，先檢查供電。

## 開發與驗收

48 kHz 下，4,096 個樣本的分析視窗涵蓋約 85 ms，每 512 個樣本（約 10.7 ms）更新一次。要量聲畫時間差，可在電腦播放短促測試音，用另一支手機同時錄下外放聲音和畫面。測試狀態與通過條件見 [docs/PROGRESS.md](docs/PROGRESS.md)。

## 專案結構

```text
Arduino_Final_Project/
├── pc/                         電腦端程式（python -m pc）
│   ├── config.py               共用設定：音訊視窗、更新率、序列埠、螢幕、ESP32 腳位
│   ├── audio.py                CABLE Output 擷取、測試音、音訊視窗
│   ├── protocol.py             封包編碼與解析
│   ├── gfx.py                  RGB565 工具與 TFT 畫面模擬
│   ├── screen.py               依模式分派繪圖（對應韌體的 Screen）
│   ├── main.py                 主迴圈與命令列參數
│   ├── preview.py              預覽視窗
│   ├── link.py                 序列埠連線
│   ├── gen_headers.py          產生韌體標頭檔
│   └── modes/
│       ├── __init__.py         模式登錄表（順序＝模式編號＝按鈕循環順序）
│       ├── bars/               柱狀頻譜（Alex）：config／compute／spec／draw
│       └── mode_b/             模式 B，暫定名稱（組員）：多層流動音浪
├── firmware/
│   ├── src/                    ESP32 韌體（PlatformIO）
│   │   ├── main.cpp            TFT 初始化、封包接收、按鈕、模式回報
│   │   ├── protocol.h          封包解析
│   │   ├── gfx_util.h          色彩工具
│   │   ├── batch_gfx.h         Mode B 批次繪圖轉接層（幀率測試方案 6）
│   │   ├── thingspeak_debug.*  ThingSpeak 除錯數據上傳（選用，設定範本 thingspeak_config.example.h）
│   │   ├── modes/
│   │   │   ├── modes.h         模式分派
│   │   │   ├── bars/           柱狀頻譜的韌體繪圖（Alex）
│   │   │   └── mode_b/         模式 B 的韌體繪圖（組員）
│   │   └── generated/          自動產生的常數與色表，不要手動修改
│   └── host_test/parity.cpp    在電腦上執行韌體繪圖，和 Python 逐像素比對
├── tools/
│   ├── check.py                開發檢查（push 前必跑）
│   ├── perf_sim.py             估算每幀寫入像素與繪圖時間（幀率計劃用）
│   └── test_vb_cable.py        VB-CABLE 擷取診斷
├── docs/
│   ├── DEVELOPMENT.md          開發規則、分工、環境設定
│   ├── PROTOCOL.md             序列埠封包格式
│   ├── PARAMETERS.md           參數說明
│   ├── TFT_WIRING.md           TFT 與按鈕接線
│   ├── PERF_PLAN.md            TFT 幀率改善計劃與測試步驟
│   └── PROGRESS.md             進度與驗收條件
├── assets/                     架構圖
├── AGENTS.md、CLAUDE.md         給 AI 程式助理的規則
├── platformio.ini              PlatformIO 編譯與燒錄設定
└── requirements.txt            Python 套件
```

歸屬分成三類：`bars/` 由 Alex 負責，`mode_b/` 由組員負責，其餘都是共用部分，修改規則見 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)。另外有幾個資料夾只存在本機、不納入 Git：`.venv/` 是 Python 環境，`.pio/` 是 PlatformIO 編譯產物，`archive/` 是舊版預覽，`audioshare-2.2.2-win/` 和 `VBCABLE_Driver_Pack46/` 是第三方工具與驅動。

## 參考資料

- [AudioShare 官方說明](https://github.com/ysbing/AudioShare/blob/main/docs/README.zh-CN.md) · [ADB 與 USB 偵錯](https://developer.android.com/tools/adb)
- [VB-Audio VB-CABLE](https://vb-audio.com/Cable/) · [Windows 應用程式音訊輸出設定](https://support.microsoft.com/en-us/windows/hardware/audio/fix-app-audio-not-working-while-system-sounds-work-in-windows) · [python-sounddevice 使用文件](https://python-sounddevice.readthedocs.io/)
- [Ai-Thinker NodeMCU-32S 規格書](https://robu-prod-media.s3.ap-south-1.amazonaws.com/uploads/2019/12/Ai-Thinker-NodeMCU-32S-ESP32-Development-Board.pdf) · [Adafruit ILI9341 函式庫](https://github.com/adafruit/Adafruit_ILI9341)
