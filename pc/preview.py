"""TFT 預覽視窗：把模擬的 320×240 RGB565 畫面以整數倍最近鄰放大顯示。"""

import time
import tkinter as tk

from . import config
from .modes import MODES


def run_preview(app, scale=3):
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
    root.bind("<space>", lambda _event: app.press_button())

    frames = 0
    fps = 0.0
    last_fps = time.monotonic()

    def present():
        rgb = app.canvas.to_rgb888()
        if scale > 1:
            rgb = np.repeat(np.repeat(rgb, scale, axis=0), scale, axis=1)
        header = f"P6\n{rgb.shape[1]} {rgb.shape[0]}\n255\n".encode("ascii")
        image.configure(data=header + rgb.tobytes(), format="PPM")

    def update():
        nonlocal frames, fps, last_fps
        now = time.monotonic()
        packet = app.tick(now)
        present()
        frames += 1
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
        info.configure(text=(
            f"{app.source.description}\n模式：{modes}　｜　{app.mode.status()}\n"
            f"{fps:4.1f} FPS　｜　封包 {len(packet)} B ≈ {len(packet) * fps:.0f} B/s　｜　ESP32：{esp}"
        ))
        spent = round((time.monotonic() - now) * 1000)
        root.after(max(1, config.REFRESH_MS - spent), update)

    present()
    root.after(config.REFRESH_MS, update)
    root.mainloop()
