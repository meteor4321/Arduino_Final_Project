"""產生韌體標頭檔：firmware/src/generated/common_spec.h 與每個模式的 <key>_spec.h。

    python -m pc.gen_headers          產生／更新
    python -m pc.gen_headers --check  只檢查是否過期（有過期時回傳 1）

改了 pc/config.py、pc/protocol.py、pc/modes/ 底下任何會影響畫面或封包的值後都要執行，
並把產生的檔案一起 commit。不要手動修改 generated/ 裡的檔案。
"""

import argparse
from pathlib import Path
import sys

from . import config, protocol
from .modes import MODES

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "firmware" / "src" / "generated"
BANNER = "// 由 python -m pc.gen_headers 自動產生，請勿手動修改。\n#pragma once\n#include <stdint.h>\n\n"


def common_text():
    modes = "\n".join(
        f"constexpr uint8_t MODE_{info.key.upper()} = {index};  // {info.title}（{info.owner}）"
        for index, info in enumerate(MODES)
    )
    sizes = ", ".join(str(info.payload_size) for info in MODES)
    return f"""constexpr int TFT_ROTATION = {config.SCREEN_ROTATION};
constexpr int SCREEN_W = {config.SCREEN_W};
constexpr int SCREEN_H = {config.SCREEN_H};

constexpr int PIN_TFT_CS = {config.PIN_TFT_CS};
constexpr int PIN_TFT_DC = {config.PIN_TFT_DC};
constexpr int PIN_TFT_RST = {config.PIN_TFT_RST};
constexpr int PIN_TFT_BL = {config.PIN_TFT_BL};
constexpr int PIN_MODE_BUTTON = {config.PIN_MODE_BUTTON};
constexpr uint32_t BUTTON_DEBOUNCE_MS = {config.BUTTON_DEBOUNCE_MS};

constexpr uint32_t SERIAL_BAUD = {config.SERIAL_BAUD};
constexpr uint32_t SIGNAL_TIMEOUT_MS = {config.SIGNAL_TIMEOUT_MS};
constexpr uint32_t MODE_REPORT_INTERVAL_MS = {config.MODE_REPORT_INTERVAL_MS};

constexpr uint8_t SYNC0 = 0x{protocol.SYNC0:02X};
constexpr uint8_t SYNC_FRAME = 0x{protocol.SYNC_FRAME:02X};
constexpr uint8_t SYNC_REPORT = 0x{protocol.SYNC_REPORT:02X};
constexpr uint8_t SYNC_DEBUG = 0x{protocol.SYNC_DEBUG:02X};
constexpr int DEBUG_SIZE = {protocol.DEBUG_SIZE};
constexpr uint8_t DEBUG_OVERLAY = 0x{protocol.DEBUG_OVERLAY:02X};
constexpr int HEADER_SIZE = {protocol.HEADER_SIZE};
constexpr int MAX_PAYLOAD = {protocol.MAX_PAYLOAD};

{modes}
constexpr uint8_t MODE_COUNT = {len(MODES)};
static const uint8_t MODE_PAYLOAD_SIZE[MODE_COUNT] = {{{sizes}}};
"""


def outputs():
    files = {"common_spec.h": BANNER + common_text()}
    for info in MODES:
        files[f"{info.key}_spec.h"] = BANNER + info.header_text()
    return files


def stale_files():
    stale = []
    for name, text in outputs().items():
        path = OUT_DIR / name
        try:
            current = path.read_text(encoding="utf-8")
        except OSError:
            current = None
        if current != text:
            stale.append(name)
    return stale


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="只檢查，不寫入")
    args = parser.parse_args()
    if args.check:
        stale = stale_files()
        for name in stale:
            print(f"過期：firmware/src/generated/{name}")
        return 1 if stale else 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, text in outputs().items():
        (OUT_DIR / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"已更新 firmware/src/generated/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
