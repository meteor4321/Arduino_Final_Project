"""柱狀頻譜模式（bars）。負責人：Alex。"""

from .. import ModeInfo
from . import draw, spec
from .compute import BarsMode

MODE = ModeInfo(
    key="bars",
    title="柱狀頻譜",
    owner="Alex",
    create=BarsMode,
    draw=draw,
    payload_size=spec.PAYLOAD_SIZE,
    header_text=spec.header_text,
)
