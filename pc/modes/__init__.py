"""模式登錄表。MODES 的順序就是模式編號（0、1、…），也是實體按鈕循環切換的順序。

新增或改名模式時只改這裡和各模式自己的資料夾，然後執行 python -m pc.gen_headers；
韌體端的 firmware/src/modes/modes.h 也要加上對應的分派。規則見 docs/DEVELOPMENT.md。
"""

from dataclasses import dataclass
from types import ModuleType
from typing import Callable


@dataclass(frozen=True)
class ModeInfo:
    key: str  # 資料夾與 C++ namespace 名稱，只用小寫英文、數字與底線
    title: str  # 顯示在預覽視窗的名稱
    owner: str  # 負責人，方便知道改動要找誰確認
    create: Callable  # create(np, rate, channels) → 有 update()/payload()/status() 的物件
    draw: ModuleType  # 有 View、begin(gfx, view)、draw(gfx, view, payload) 的模組
    payload_size: int  # 每幀 payload 的位元組數（固定長度，韌體會檢查）
    header_text: Callable  # 回傳韌體標頭檔內容（包在 namespace <key> 裡）


from . import bars, mode_b  # noqa: E402

MODES = (bars.MODE, mode_b.MODE)


def mode_ids():
    return {info.key: index for index, info in enumerate(MODES)}
