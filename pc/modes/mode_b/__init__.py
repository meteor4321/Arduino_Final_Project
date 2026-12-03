"""第二種頻譜模式（mode_b，暫定名稱）。負責人：組員。

目前是可運作的範本：顯示整體音量的橫條。組員可以直接改寫這個資料夾，
或依 docs/DEVELOPMENT.md 的步驟改成正式名稱。
"""

from .. import ModeInfo
from . import draw, spec
from .compute import ModeB

MODE = ModeInfo(
    key="mode_b",
    title="模式 B（暫定）",
    owner="組員",
    create=ModeB,
    draw=draw,
    payload_size=spec.PAYLOAD_SIZE,
    header_text=spec.header_text,
)
