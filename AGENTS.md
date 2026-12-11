# AI 程式助理須知

這個專案由兩人平行開發：Alex 負責 `bars`（柱狀頻譜），組員負責 `mode_b`（暫定名稱）。動手前先讀 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)，以下是一定要遵守的重點。

## 範圍

- 只修改使用者指定的模式資料夾：`pc/modes/<key>/` 和 `firmware/src/modes/<key>/`。
- 共用檔案（`pc/` 底下模式資料夾以外的檔案、`firmware/src/` 底下模式資料夾以外的檔案、`tools/`、`platformio.ini`、規則文件）只有在使用者明確要求時才改，並提醒使用者這需要開 PR 讓另一位組員確認。
- 不要修改 `firmware/src/generated/`，那是 `python -m pc.gen_headers` 產生的。
- `archive/` 不在 Git 裡（只存在部分成員的電腦），不要修改或依賴它。

## 畫面一致性

- Python 的 `draw.py` 和韌體的 `<key>_draw.h` 要逐行對應，改一邊就要在同一次修改裡改另一邊。
- 繪圖只用 `fillScreen`、`fillRect`、`drawFastHLine`、`drawFastVLine`、`drawPixel`、`writeColumn`（見 docs/DEVELOPMENT.md），而且只用整數運算。浮點數計算放在 `compute.py` 或 `spec.py`。
- payload 長度必須固定，等於該模式 `spec.py` 的 `PAYLOAD_SIZE`，最多 200 位元組。

## 完成前

```powershell
python -m pc.gen_headers   # 改了任何 config.py／spec.py 之後
python tools/check.py      # 必須全部通過
```

- `firmware/src/generated/` 的變更要一起 commit。
- 改了指令、路徑或規則時，同時更新 `README.md`、`docs/DEVELOPMENT.md` 或本檔。
- 在自己的分支 commit；除非使用者要求，不要直接 push 到 `main`。
- 文件與註解使用台灣繁體中文。
