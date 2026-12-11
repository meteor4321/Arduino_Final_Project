"""頻譜視覺化主程式：擷取音訊 → 目前模式計算 → 封包 → TFT 預覽（與 ESP32）。

    python -m pc                     即時音訊（CABLE Output），開啟 TFT 預覽
    python -m pc --tone 1000         用測試音代替音訊
    python -m pc --mode mode_b       從指定模式開始
    python -m pc --serial COM5       同時送到 ESP32；模式改由 ESP32 的實體按鈕決定
    python -m pc --serial COM5 --debug  每秒在終端機印出實際送出幀數與 write 失敗次數，並讓 TFT 顯示除錯覆蓋層
    python -m pc --serial COM5 --no-paced  改回由 Tk 計時送封包（預設在獨立執行緒以固定節奏送，方案 5）
    python -m pc --serial COM5 --refresh-ms 16 --hop 512   改回舊的送幀頻率（預設 10 ms、256，見 docs/PERF_PLAN.md）
    python -m pc --aa                Mode B 預覽開啟反鋸齒（燒 perf8_modeb_aa 時加上，預覽才和 TFT 一致）
    python -m pc --no-column         Mode B 預覽改回舊的逐段繪圖（預設是逐欄合成，對應韌體預設）

沒有接 ESP32 時，在預覽視窗按空白鍵模擬實體按鈕。
"""

import argparse
import sys
import time

from . import config
from .audio import AudioWindow, CableSource, ToneSource
from .gfx import Rgb565Canvas
from .modes import MODES, mode_ids
from .protocol import DEBUG_OVERLAY, FrameReader, encode_debug, encode_frame
from .screen import Screen


class App:
    """主迴圈的狀態。tick() 每 REFRESH_MS 呼叫一次。"""

    def __init__(self, np, source, link=None, start_mode=0):
        self.np = np
        self.source = source
        self.link = link
        self.window = AudioWindow(np, source.rate, source.channels)
        self.canvas = Rgb565Canvas(np)
        self.screen = Screen(self.canvas, start_mode)
        self.reader = FrameReader()  # 預覽端也像 ESP32 一樣從位元組流解出幀
        self.seq = 0
        self.last_block = self.last_update = time.monotonic()
        self.silent = True
        self.debug = False  # --debug：每秒印出實際送出幀數與 write 失敗次數
        self.debug_start = None
        self.debug_sent = 0
        self.debug_dropped = 0
        self.switch(start_mode)

    @property
    def info(self):
        return MODES[self.mode_index]

    def switch(self, index):
        """切換模式：重新建立該模式的計算狀態，並重畫預覽畫面。"""
        self.mode_index = index % len(MODES)
        self.mode = self.info.create(self.np, self.source.rate, self.source.channels)
        if self.screen.mode != self.mode_index:
            self.screen.set_mode(self.mode_index)

    def press_button(self):
        """預覽中模擬 ESP32 的按鈕；接上 ESP32 時由實體按鈕決定，這裡不動作。"""
        if self.link is None:
            self.switch(self.mode_index + 1)

    def tick(self, now):
        if self.link is not None:
            reported = self.link.poll_mode()
            if reported is not None and reported < len(MODES) and reported != self.mode_index:
                self.switch(reported)

        blocks = self.source.take_blocks(now)
        if blocks:
            for block in blocks:
                self.window.push(block)
            self.last_block = now
            self.silent = False
            event = "new"
        elif not self.silent and now - self.last_block > config.SILENCE_TIMEOUT_S:
            self.window.clear()
            self.silent = True
            event = "silent"
        else:
            event = "hold"
        self.mode.update(self.window, event, max(0.0, now - self.last_update))
        self.last_update = now

        packet = encode_frame(self.mode_index, self.seq, self.mode.payload())
        self.seq = (self.seq + 1) & 0xFF
        if self.link is not None:
            self.link.send(packet)
            if self.debug:
                self.debug_report(now)
        self.drew = False
        for byte in packet:
            frame = self.reader.feed(byte)
            if frame is not None:
                self.drew = self.screen.on_frame(frame[0], frame[2]) or self.drew
        return packet


    def debug_report(self, now):
        """--debug：累計送出的幀數，每秒在終端機印一行，並送除錯控制封包讓 ESP32 顯示覆蓋層。
        對照 ESP32 覆蓋層的 rx 判斷瓶頸。"""
        if self.debug_start is None:
            self.debug_start, self.debug_sent, self.debug_dropped = now, 0, self.link.dropped
            self.link.send(encode_debug(DEBUG_OVERLAY))
            return
        self.debug_sent += 1
        elapsed = now - self.debug_start
        if elapsed >= 1.0:
            dropped = self.link.dropped - self.debug_dropped
            print(f"[debug] 送出 {self.debug_sent / elapsed:5.1f} 幀/秒　write 失敗 {dropped}", flush=True)
            self.debug_start, self.debug_sent, self.debug_dropped = now, 0, self.link.dropped
            self.link.send(encode_debug(DEBUG_OVERLAY))


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--tone", type=float, nargs="?", const=1000, help="用測試音代替音訊，預設 1000 Hz")
    source.add_argument("--device", type=int, help="指定 CABLE Output 的輸入索引")
    parser.add_argument("--mode", choices=[info.key for info in MODES], default=MODES[0].key,
                        help="起始模式（沒接 ESP32 時有效）")
    parser.add_argument("--scale", type=int, default=3, choices=range(1, 7), metavar="1-6",
                        help="預覽畫面整數放大倍率，預設 3")
    parser.add_argument("--serial", metavar="COM埠", help="同時把封包送到 ESP32，例如 COM5")
    parser.add_argument("--debug", action="store_true",
                        help="每秒在終端機印出實際送出幀數與 write 失敗次數，並讓 TFT 顯示除錯覆蓋層（需要 --serial）")
    parser.add_argument("--paced", action=argparse.BooleanOptionalAction, default=True,
                        help="計算與送封包在獨立執行緒以固定節奏執行，預覽約每秒 30 次（預設開啟；--no-paced 改回由 Tk 計時）")
    parser.add_argument("--refresh-ms", type=int, metavar="N",
                        help=f"送幀間隔（毫秒），覆寫 REFRESH_MS（預設 {config.REFRESH_MS}）；小於 16 時不要加 --no-paced")
    parser.add_argument("--aa", action="store_true",
                        help="Mode B 預覽開啟反鋸齒，對應韌體的 PERF_MODEB_AA（perf8_modeb_aa）")
    parser.add_argument("--column", action=argparse.BooleanOptionalAction, default=True,
                        help="Mode B 預覽用逐欄合成，對應韌體的 PERF_MODEB_COLUMN（預設開啟；--no-column 關閉）")
    parser.add_argument("--hop", type=int, metavar="N",
                        help=f"每批新音訊的樣本數，覆寫 HOP_SIZE（預設 {config.HOP_SIZE}），例如 256")
    args = parser.parse_args(argv)
    if args.tone is not None and not 20 <= args.tone < 20000:
        parser.error("測試頻率需介於 20 Hz 和 20 kHz 之間")
    if args.debug and not args.serial:
        parser.error("--debug 需要搭配 --serial")
    if args.refresh_ms is not None and not 1 <= args.refresh_ms <= 1000:
        parser.error("--refresh-ms 需介於 1 和 1000 之間")
    if args.hop is not None and not 1 <= args.hop <= config.FFT_SIZE:
        parser.error(f"--hop 需介於 1 和 {config.FFT_SIZE} 之間")
    return args


def apply_overrides(args):
    """把測試用參數寫回 config，之後的音訊來源、主迴圈與預覽都讀到新值。"""
    if args.refresh_ms is not None:
        config.REFRESH_MS = args.refresh_ms
        if args.refresh_ms < 16 and not args.paced:
            print("提醒：--refresh-ms 小於 16 時，Windows 上 Tk 的計時精度不夠，建議拿掉 --no-paced。")
    if args.hop is not None:
        config.HOP_SIZE = args.hop
    from .modes.mode_b import draw as mode_b_draw
    mode_b_draw.AA = args.aa
    mode_b_draw.COLUMN = args.column


def main(argv=None):
    args = parse_args(argv)
    apply_overrides(args)
    try:
        import numpy as np
        sd = None
        if args.tone is None:
            import sounddevice as sd
    except (ImportError, OSError) as error:
        print(f"無法載入音訊套件（{error}）。請執行 python -m pip install -r requirements.txt", file=sys.stderr)
        return 2

    from .gen_headers import stale_files
    if stale_files():
        print("提醒：firmware/src/generated/ 與目前參數不一致，請執行 python -m pc.gen_headers。")

    link = None
    try:
        source = ToneSource(np, args.tone) if sd is None else CableSource(sd, args.device)
        if args.serial:
            from .link import SerialLink
            link = SerialLink(args.serial)
        with source:
            app = App(np, source, link, mode_ids()[args.mode])
            app.debug = args.debug
            from .preview import run_preview
            run_preview(app, args.scale, args.paced)
    except Exception as error:  # 裝置、序列埠或視窗無法啟動時給出可讀訊息
        if sd is not None and isinstance(error, sd.PortAudioError) or isinstance(error, (RuntimeError, OSError)):
            print(f"無法啟動（{error}）", file=sys.stderr)
            return 2
        raise
    finally:
        if link is not None:
            link.close()
    return 0
