"""TFT 預覽視窗：把模擬的 320×240 RGB565 畫面以整數倍最近鄰放大顯示。

paced=False（python -m pc --no-paced）時由 Tk 的 after() 每 REFRESH_MS 呼叫一次 app.tick() 並更新畫面。
paced=True（預設，方案 5，
見 docs/PERF_PLAN.md），計算與送封包改在獨立執行緒以 time.perf_counter() 固定節奏執行，
Tk 只負責約每秒 30 次顯示最新畫面；兩個執行緒以同一把鎖存取 app。
"""

import threading
import time
import tkinter as tk

from . import config
from .modes import MODES


PACED_DISPLAY_MS = 33  # --paced 時預覽視窗的更新間隔（約每秒 30 次）


class PacedTicker:
    """--paced：在獨立執行緒以固定節奏呼叫 app.tick()，不受 Tk 計時精度與畫面編碼影響。"""

    def __init__(self, app, lock):
        self.app = app
        self.lock = lock
        self.packet = b""
        self.ticks = 0
        self.error = None
        self.running = True
        self.thread = threading.Thread(target=self.run, name="paced-ticker", daemon=True)

    def run(self):
        period = config.REFRESH_MS / 1000
        due = time.perf_counter()
        try:
            while self.running:
                with self.lock:
                    self.packet = self.app.tick(time.monotonic())
                    self.ticks += 1
                due += period
                wait = due - time.perf_counter()
                if wait > 0:
                    time.sleep(wait)
                elif wait < -period:  # 落後超過一幀（例如視窗被拖動）：重新對齊，不連續補送
                    due = time.perf_counter()
        except Exception as error:  # 交給 Tk 執行緒顯示，避免執行緒靜默結束
            self.error = error
            self.running = False

    def stop(self):
        self.running = False
        self.thread.join(timeout=1)


def run_preview(app, scale=3, paced=False):
    np = app.np
    root = tk.Tk()
    root.title(f"TFT 預覽 — ILI9341 {config.SCREEN_W}×{config.SCREEN_H} RGB565（×{scale}）")
    root.configure(bg="#202020")
    root.resizable(False, False)
    width, height = config.SCREEN_W * scale, config.SCREEN_H * scale
    screen = tk.Canvas(root, width=width, height=height, bg="black", highlightthickness=0)
    screen.pack(padx=12, pady=(12, 6))
    info = tk.Label(root, anchor="w", bg="#202020", fg="#c8c8c8", justify="left", font=("Consolas", 10))
    info.pack(fill="x", padx=12, pady=(0, 10))
    image = tk.PhotoImage(master=screen, width=width, height=height)
    screen.create_image(0, 0, anchor="nw", image=image)
    lock = threading.Lock()
    ticker = PacedTicker(app, lock) if paced else None

    def press(_event):
        with lock:
            app.press_button()

    root.bind("<space>", press)

    frames = 0
    fps = 0.0
    last_fps = time.monotonic()

    def present():
        with lock:
            rgb = app.canvas.to_rgb888()
        if scale > 1:
            rgb = np.repeat(np.repeat(rgb, scale, axis=0), scale, axis=1)
        header = f"P6\n{rgb.shape[1]} {rgb.shape[0]}\n255\n".encode("ascii")
        image.configure(data=header + rgb.tobytes(), format="PPM")

    def update():
        nonlocal frames, fps, last_fps
        now = time.monotonic()
        if ticker is None:
            packet = app.tick(now)
            frames += 1
        else:
            if ticker.error is not None:
                root.destroy()
                raise ticker.error
            with lock:
                packet = ticker.packet
                frames, ticker.ticks = frames + ticker.ticks, 0
        present()
        if now - last_fps >= 0.5:
            fps = frames / (now - last_fps)
            frames, last_fps = 0, now
        modes = " / ".join(
            f"[{info.title}]" if index == app.mode_index else info.title for index, info in enumerate(MODES)
        )
        if app.link is None:
            esp = "未連接（空白鍵＝模擬按鈕）"
        else:
            esp = f"{app.link.name}，丟棄 {app.link.dropped}（用實體按鈕切換）"
        with lock:
            status = app.mode.status()
        paced_note = "（--paced）" if ticker is not None else ""
        info.configure(text=(
            f"{app.source.description}\n模式：{modes}　｜　{status}\n"
            f"{fps:4.1f} FPS{paced_note}　｜　封包 {len(packet)} B ≈ {len(packet) * fps:.0f} B/s　｜　ESP32：{esp}"
        ))
        interval = config.REFRESH_MS if ticker is None else PACED_DISPLAY_MS
        spent = round((time.monotonic() - now) * 1000)
        root.after(max(1, interval - spent), update)

    present()
    if ticker is not None:
        ticker.thread.start()
    root.after(config.REFRESH_MS, update)
    try:
        root.mainloop()
    finally:
        if ticker is not None:
            ticker.stop()
