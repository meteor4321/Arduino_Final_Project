# 開發規則

這份文件給 Alex、組員，以及兩人使用的 AI 程式助理共同遵守。規則的目的是讓兩種模式能平行開發，同時保證「電腦預覽看到的畫面＝TFT 實際畫出的畫面」。

## 模式與分工

| 編號 | key | 名稱 | 負責人 | Python | 韌體 |
| --- | --- | --- | --- | --- | --- |
| 0 | `bars` | 柱狀頻譜 | Alex | `pc/modes/bars/` | `firmware/src/modes/bars/` |
| 1 | `mode_b` | 模式 B（暫定名稱） | 組員 | `pc/modes/mode_b/` | `firmware/src/modes/mode_b/` |

`mode_b` 是預設的暫定名稱，目前內容是一個可運作的音量條範本，組員可以整個改寫。要換成正式名稱時，照下面「改名或新增模式」的步驟做。編號就是 `pc/modes/__init__.py` 裡 `MODES` 的順序，也是實體按鈕循環切換的順序。

**自己的模式資料夾**可以自由修改，不需要對方同意。**共用的檔案**（下表）會影響兩種模式，修改要開 PR，並在 PR 說明寫清楚原因，等對方看過再合併。

| 共用檔案 | 內容 |
| --- | --- |
| `pc/config.py` | 音訊視窗、更新率、序列埠、螢幕、腳位 |
| `pc/audio.py`、`pc/protocol.py`、`pc/gfx.py`、`pc/screen.py` | 音訊來源、封包、RGB565 畫布、模式分派 |
| `pc/main.py`、`pc/preview.py`、`pc/link.py`、`pc/gen_headers.py` | 主迴圈、預覽視窗、序列埠、標頭檔產生器 |
| `pc/modes/__init__.py` | 模式登錄表 |
| `firmware/src/main.cpp`、`protocol.h`、`gfx_util.h`、`modes/modes.h` | 韌體主程式、封包、色彩工具、模式分派 |
| `firmware/host_test/`、`tools/`、`platformio.ini`、`requirements.txt` | 測試、工具與建置設定 |
| `docs/DEVELOPMENT.md`、`docs/PROTOCOL.md`、`AGENTS.md` | 規則文件 |

## 每個模式要實作的東西

Python 端（`pc/modes/<key>/`）：

- `config.py`：這個模式自己的參數。
- `compute.py`：一個類別，建構子是 `(np, rate, channels)`，並提供三個方法：
  - `update(window, event, dt)`：每幀呼叫一次。`window.samples` 是最新 4096 個樣本（形狀為樣本數×聲道數）；`event` 是 `"new"`（有新音訊）、`"hold"`（暫時沒有新音訊）或 `"silent"`（逾時視為靜音）；`dt` 是距上一幀的秒數。
  - `payload()`：回傳這一幀要送給 ESP32 的 `bytes`，長度必須固定等於 `PAYLOAD_SIZE`，最多 200 位元組。
  - `status()`：顯示在預覽視窗下方的一行文字。
- `spec.py`：版面、RGB565 顏色、`PAYLOAD_SIZE`、payload 的編碼，以及 `header_text()`。`header_text()` 回傳包在 `namespace <key> { ... }` 裡的 C++ 常數。
- `draw.py`：`View` 類別（記住上一幀畫了什麼）、`begin(gfx, view)`（切到這個模式或逾時時畫整個畫面）、`draw(gfx, view, payload)`（畫一幀）。
- `__init__.py`：建立 `MODE = ModeInfo(...)`。

韌體端（`firmware/src/modes/<key>/<key>_draw.h`）：在 `namespace <key>` 裡提供 `View`、`begin(gfx, view)` 和 `draw(gfx, view, payload)`，內容要和 Python 的 `draw.py` 逐行對應。

## 繪圖規則

畫面要一致，靠的是兩邊執行一模一樣的繪圖步驟，所以：

1. 只能使用 `fillScreen`、`fillRect`、`drawFastHLine`、`drawFastVLine`、`drawPixel`。這些是 `pc/gfx.py` 的 `Rgb565Canvas` 和 Adafruit_GFX 都有的方法。需要新的繪圖指令時，要在 `pc/gfx.py`、`firmware/host_test/parity.cpp` 的 `MockGfx` 一起加，並且屬於共用修改。
2. 繪圖只用整數運算。除法只用在非負數上，Python 用 `//`，C++ 用 `/`。顏色混合用共用的 `blend565`。
3. 浮點數計算（FFT、平滑、色表）放在電腦端。要給韌體用的表格（例如色階），在 `spec.py` 先算好，再由 `header_text()` 輸出成常數。
4. `draw.py` 和 `<key>_draw.h` 的函式名稱、變數名稱和步驟要一一對應。改一邊，另一邊也要在同一個 commit 裡改。
5. 不要在 `draw()` 裡每幀 `fillScreen`，那會讓 TFT 閃爍。只重畫有變化的區域，並負責把上一幀留下的部分補回背景。
6. TFT 每秒大約只能整片重畫 30 次，所以每幀實際要畫的像素越少越好。

## 改了參數之後

改了 `pc/config.py`、`pc/protocol.py` 或任何模式的 `config.py`、`spec.py`，只要會影響畫面或封包：

```powershell
python -m pc.gen_headers   # 更新 firmware/src/generated/
python tools/check.py      # 全部通過再 commit
```

`firmware/src/generated/` 的檔案要一起 commit，不要手動修改。只改 Python 計算（例如平滑時間），標頭檔不會變，但照樣跑一次檢查也沒關係。

## 分支、commit 與 PR

1. 開發前先 `git pull`，確定 `main` 是最新的。
2. 在自己的分支開發，例如 `alex/bars-peak-line`、`<組員>/mode-b-wave`，不要直接在 `main` 上改。
3. commit 前執行 `python tools/check.py`。電腦上有 g++（例如安裝 MSYS2 或 MinGW）時，它會同時編譯韌體繪圖並逐像素比對；沒有的話會略過這一項。
4. push 自己的分支，在 GitHub 開 PR 到 `main`。只改自己模式資料夾的 PR 可以自行合併；動到共用檔案的 PR 要等對方看過。
5. 合併後雙方都 `git pull`，再重新燒錄韌體。韌體和電腦端程式要用同一個版本，否則模式編號或 payload 長度可能對不上，ESP32 會直接忽略那些幀。

## 改名或新增模式

以把 `mode_b` 改成 `wave` 為例：

1. 把 `pc/modes/mode_b/` 改名為 `pc/modes/wave/`，並把 `__init__.py` 裡的 `key`、`title`、`owner` 改掉。
2. 把 `spec.py` 中 `header_text()` 的 `namespace mode_b` 改成 `namespace wave`。
3. 在 `pc/modes/__init__.py` 改 import 和 `MODES`。
4. 把 `firmware/src/modes/mode_b/` 改名為 `firmware/src/modes/wave/`，檔名改為 `wave_draw.h`，裡面的 namespace 和 include 的 `generated/mode_b_spec.h` 一起改。
5. 在 `firmware/src/modes/modes.h` 修改 include、`Views` 成員和兩個 `switch` 的 case（常數會變成 `MODE_WAVE`）。
6. 刪掉舊的 `firmware/src/generated/mode_b_spec.h`，執行 `python -m pc.gen_headers` 和 `python tools/check.py`。
7. 更新本文件的模式表、`README.md` 和 `AGENTS.md` 裡的名稱。

新增第三種模式也是同樣的步驟，只是改成複製一份範本資料夾，再在 `MODES` 最後面加上新模式。

## 文件

- 改了指令、路徑或規則，同一個 PR 要更新 `README.md`、本文件或 `AGENTS.md`。
- 參數說明寫在 `docs/PARAMETERS.md`，封包格式寫在 `docs/PROTOCOL.md`，接線寫在 `docs/TFT_WIRING.md`，進度寫在 `docs/PROGRESS.md`。
- `archive/` 只保存舊版程式，不再維護，新功能不要依賴它。
