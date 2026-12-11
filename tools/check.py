"""開發檢查：推 commit 前執行 python tools/check.py，全部通過再 push。

1. firmware/src/generated/ 是否與目前參數一致（不一致請執行 python -m pc.gen_headers）
2. 封包編碼、解碼與重新同步
3. 每個模式都能計算、編碼並畫出 payload，長度符合登錄的 PAYLOAD_SIZE
4. 若電腦上有 g++：編譯 firmware/host_test/parity.cpp，與 Python 預覽逐像素比對
   （bars 的 dirty span 新路徑、PERF_DIRTY_SPAN=0 舊路徑、Mode B 批次繪圖轉接層、Mode B 反鋸齒各編一次；
     反鋸齒另外用 Python 的 mode_b draw.AA＝True 重跑一次模擬）
   （含模式切換、雜訊位元組、CRC 錯誤與非目前模式的幀）
"""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from pc import config, protocol  # noqa: E402
from pc.gen_headers import stale_files  # noqa: E402
from pc.main import App  # noqa: E402
from pc.modes import MODES  # noqa: E402
from pc.modes.mode_b import draw as mode_b_draw  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(f"{'通過' if ok else '失敗'}  {name}{('：' + detail) if detail and not ok else ''}")
    if not ok:
        failures.append(name)


class SyntheticSource:
    """可重現的「音樂」：低音鼓點、移動的旋律、高頻與雜訊，中間有一段靜音。"""

    rate, channels = 48000, 2
    description = "合成測試訊號"

    def __init__(self):
        self.t = 0
        self.tick = 0
        self.rng = np.random.default_rng(1)

    def take_blocks(self, _now):
        f = self.tick
        self.tick += 1
        if 450 <= f < 520:  # 靜音段：測試逾時清零
            return []
        n = np.arange(config.HOP_SIZE) + self.t
        self.t += config.HOP_SIZE
        block = np.zeros((config.HOP_SIZE, 2), np.float32)
        for hz, amp in ((55, .3 * (f % 30 < 4)), (220 * 2 ** ((f // 40) % 5 / 12), .05),
                        (3000, .02 * (1 + np.sin(f / 9))), (9000, .01)):
            block += (amp * np.sin(2 * np.pi * hz * n / self.rate))[:, None].astype(np.float32)
        block += self.rng.normal(0, .002, block.shape).astype(np.float32)
        return [block]


def check_protocol():
    reader = protocol.FrameReader()
    frames = []
    payload = bytes(range(48))
    good = protocol.encode_frame(1, 7, payload)
    bad = bytearray(good)
    bad[10] ^= 0xFF
    for byte in bytes([0xA5, 0x13, 0xA5]) + bytes(bad) + good + bytes([0xA5, 0x5A, 0, 0, 250]) + good:
        frame = reader.feed(byte)
        if frame:
            frames.append(frame)
    check("封包解碼與重新同步", frames == [(1, 7, payload)] * 2, str(frames[:3]))
    check("CRC 錯誤計數", reader.crc_errors == 1, str(reader.crc_errors))
    # 除錯控制封包（含 CRC 錯誤的）夾在畫面幀之間時，畫面幀仍要正確解析。
    reader = protocol.FrameReader()
    frames = []
    bad_debug = bytearray(protocol.encode_debug(1))
    bad_debug[-1] ^= 0xFF
    stream = (protocol.encode_debug(1) + good + bytes(bad_debug) + good
              + protocol.encode_debug(0))
    for byte in stream:
        frame = reader.feed(byte)
        if frame:
            frames.append(frame)
    check("除錯控制封包解碼與重新同步",
          reader.debug_count == 2 and reader.debug_flags == 0 and reader.crc_errors == 1 and len(frames) == 2,
          f"debug_count={reader.debug_count} flags={reader.debug_flags} crc={reader.crc_errors} frames={len(frames)}")
    rr = protocol.ReportReader()
    got = [m for b in bytes([1, 0xA5]) + protocol.encode_report(1) + bytes([0xA5, 0x5B, 2, 0]) if (m := rr.feed(b)) is not None]
    check("模式回報解碼", got == [1], str(got))


def simulate():
    """跑 Python 預覽的完整流程，回傳 (位元組流, 模式切換表, 每次畫完的畫面)。"""
    source = SyntheticSource()
    app = App(np, source)
    stream, switches, shots = bytearray(), [], [app.canvas.pixels.copy()]
    plan = {200: 1, 330: 0, 600: 1}  # 第幾幀切換到哪個模式（模擬按鈕）
    now = 0.0
    for f in range(700):
        if f in plan:
            switches.append((len(stream), plan[f]))
            app.switch(plan[f])
            shots.append(app.canvas.pixels.copy())
        if f % 97 == 5:  # 雜訊、CRC 錯誤的幀、非目前模式的幀：都不應該畫
            other = (app.mode_index + 1) % len(MODES)
            junk = bytes([0xA5, 0x13, 0xA5]) + protocol.encode_debug(1)
            bad = bytearray(protocol.encode_frame(app.mode_index, 0, app.mode.payload()))
            bad[-2] ^= 0x55
            wrong = protocol.encode_frame(other, 0, bytes(MODES[other].payload_size))
            for byte in junk + bytes(bad) + wrong:
                frame = app.reader.feed(byte)
                if frame and app.screen.on_frame(frame[0], frame[2]):
                    shots.append(app.canvas.pixels.copy())
            stream += junk + bad + wrong
        now += config.REFRESH_MS / 1000
        packet = app.tick(now)
        stream += packet
        if app.drew:
            shots.append(app.canvas.pixels.copy())
    return bytes(stream), switches, shots


def check_modes(shots):
    for info in MODES:
        mode = info.create(np, 48000, 2)

        class W:
            samples = np.zeros((config.FFT_SIZE, 2), np.float32)

        mode.update(W, "new", 0.016)
        size = len(mode.payload())
        check(f"模式 {info.key} 的 payload 長度", size == info.payload_size and size <= protocol.MAX_PAYLOAD,
              f"{size} ≠ {info.payload_size}")
    check("模擬流程有畫面輸出", len(shots) > 600, str(len(shots)))


def check_parity(stream, switches, shots, variants):
    compiler = shutil.which("g++") or shutil.which("clang++")
    if compiler is None:
        print("略過  韌體逐像素比對（找不到 g++／clang++）")
        return
    for name, flags in variants:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            exe = tmp / "parity.exe"
            build = subprocess.run([compiler, "-std=c++17", "-O2", *flags, "-I", str(ROOT / "firmware" / "src"),
                                    str(ROOT / "firmware" / "host_test" / "parity.cpp"), "-o", str(exe)],
                                   capture_output=True, text=True)
            if build.returncode:
                check("韌體 host 測試編譯", False, build.stderr[-2000:])
                return
            (tmp / "stream.bin").write_bytes(stream)
            (tmp / "switch.txt").write_text("".join(f"{o} {m}\n" for o, m in switches))
            subprocess.run([str(exe), str(tmp / "stream.bin"), str(tmp / "switch.txt"), str(tmp / "out.bin")],
                           check=True)
            got = np.fromfile(tmp / "out.bin", dtype=np.uint16).reshape(-1, config.SCREEN_H, config.SCREEN_W)
        same = len(got) == len(shots) and all(np.array_equal(a, b) for a, b in zip(shots, got))
        detail = f"Python {len(shots)} 張、韌體 {len(got)} 張"
        if len(got) == len(shots) and not same:
            first = next(i for i, (a, b) in enumerate(zip(shots, got)) if not np.array_equal(a, b))
            detail += f"，第 {first} 張開始不同"
        check(name, same, detail)


def main():
    stale = stale_files()
    check("generated/ 標頭檔是最新的", not stale, "請執行 python -m pc.gen_headers（" + "、".join(stale) + "）")
    check_protocol()
    stream, switches, shots = simulate()
    check_modes(shots)
    # 韌體預設路徑之外，再用舊的整根重畫路徑（PERF_DIRTY_SPAN=0）與 Mode B 批次繪圖轉接層
    # （PARITY_MODEB_BATCH=1）各編一次，全部都要和 Python 預覽一致。
    check_parity(stream, switches, shots, (
        ("韌體與 Python 預覽逐像素一致", []),
        ("韌體舊繪圖路徑（PERF_DIRTY_SPAN=0）與 Python 預覽逐像素一致", ["-DPERF_DIRTY_SPAN=0"]),
        ("Mode B 批次繪圖轉接層與 Python 預覽逐像素一致", ["-DPARITY_MODEB_BATCH=1"]),
    ))
    # Mode B 反鋸齒與逐欄合成：Python 用對應的 draw.AA／draw.COLUMN 重跑模擬，韌體用對應的旗標編譯。
    for aa, column, name, flags in (
        (True, False, "Mode B 反鋸齒（PERF_MODEB_AA=1）", ["-DPERF_MODEB_AA=1", "-DPARITY_MODEB_BATCH=1"]),
        (False, True, "Mode B 逐欄合成（PERF_MODEB_COLUMN=1）", ["-DPERF_MODEB_COLUMN=1"]),
        (True, True, "Mode B 逐欄合成＋反鋸齒", ["-DPERF_MODEB_COLUMN=1", "-DPERF_MODEB_AA=1"]),
    ):
        mode_b_draw.AA, mode_b_draw.COLUMN = aa, column
        try:
            stream, switches, shots = simulate()
        finally:
            mode_b_draw.AA = mode_b_draw.COLUMN = False
        check_parity(stream, switches, shots, ((name + "與 Python 預覽逐像素一致", flags),))
    print("\n全部通過。" if not failures else f"\n{len(failures)} 項失敗。")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
