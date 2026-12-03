"""TFT 忠實預覽：以 320×240 RGB565 畫布模擬 ST7789 實際顯示的畫面。

每一幀都先把 DisplaySmoother 的狀態編成要送給 ESP32 的封包，再解碼回來交給
與韌體相同的繪圖函式，所以預覽看到的就是 TFT 收到同一個封包後畫出的像素。
加上 --serial 時，同一個封包也會送到 ESP32。
"""

import time
import tkinter as tk

import tft_draw
import tft_spec as spec


def open_serial(port):
    if port is None:
        return None
    try:
        import serial
    except ImportError as error:
        raise RuntimeError("使用 --serial 需要 pyserial：python -m pip install pyserial") from error
    # write_timeout=0 為非阻塞寫入；序列埠忙碌時丟棄這一幀，不拖慢預覽。
    return serial.Serial(port, spec.SERIAL_BAUD, write_timeout=0)


def show_tft_preview(spectrum, source, blocks, tone_levels, core, scale=3, serial_port=None):
    np = spectrum.np
    if not spec.header_is_current():
        print("提醒：firmware/spectrum_tft/tft_spec.h 與目前參數不一致，請執行 python tft_spec.py 更新。")
    link = open_serial(serial_port)

    root = tk.Tk()
    root.title(f"TFT 預覽 — ST7789 {spec.SCREEN_W}×{spec.SCREEN_H} RGB565（×{scale}）")
    root.configure(bg="#202020")
    root.resizable(False, False)
    width, height = spec.SCREEN_W * scale, spec.SCREEN_H * scale
    screen = tk.Canvas(root, width=width, height=height, bg="black", highlightthickness=0)
    screen.pack(padx=12, pady=(12, 6))
    info = tk.Label(root, anchor="w", bg="#202020", fg="#c8c8c8", justify="left", font=("Consolas", 10))
    info.pack(fill="x", padx=12, pady=(0, 10))
    image = tk.PhotoImage(master=screen, width=width, height=height)
    screen.create_image(0, 0, anchor="nw", image=image)

    canvas = tft_draw.Rgb565Canvas(np)
    view = tft_draw.SpectrumView()
    tft_draw.begin_screen(canvas, view)

    levels = spectrum.silence if tone_levels is None else tone_levels
    smoother = core.DisplaySmoother(np, levels)
    smoother.update(levels, 0.0)
    last_block = last_update = last_fps = time.monotonic()
    seq = frames = 0
    fps = 0.0
    dropped = 0

    def present():
        rgb = canvas.to_rgb888()
        if scale > 1:
            # 最近鄰放大：每個 TFT 像素放大成 scale×scale 的方塊，不做任何平滑。
            rgb = np.repeat(np.repeat(rgb, scale, axis=0), scale, axis=1)
        header = f"P6\n{rgb.shape[1]} {rgb.shape[0]}\n255\n".encode("ascii")
        image.configure(data=header + rgb.tobytes(), format="PPM")

    def update():
        nonlocal levels, last_block, last_update, last_fps, seq, frames, fps, dropped
        now = time.monotonic()
        pending = len(blocks)
        if pending:
            for _ in range(pending):
                levels = spectrum.push(blocks.popleft())
            last_block = now
        elif tone_levels is None and levels is not spectrum.silence and now - last_block > 0.25:
            spectrum.samples.fill(0)
            levels = spectrum.silence
        smoother.update(levels, max(0.0, now - last_update))
        last_update = now

        packet = spec.encode_frame(spec.frame_from_smoother(smoother, seq))
        seq = (seq + 1) & 0xFF
        if link is not None:
            try:
                link.write(packet)
            except Exception:  # 非阻塞寫入逾時：這一幀沒送出，下一幀會帶最新狀態。
                dropped += 1
        tft_draw.draw_frame(canvas, view, spec.decode_frame(packet))
        present()

        frames += 1
        if now - last_fps >= 0.5:
            fps = frames / (now - last_fps)
            frames, last_fps = 0, now
        peak = smoother.peak
        if peak is None:
            status = "目前無明顯訊號"
        else:
            low, high = spectrum.edges[peak:peak + 2]
            status = f"最強頻帶 #{peak + 1}  {low:.0f}–{high:.0f} Hz"
        serial_text = f"{serial_port}（丟棄 {dropped}）" if link is not None else "未連接"
        info.configure(text=(
            f"{source}\n{status}　｜　{fps:4.1f} FPS　｜　封包 {spec.PACKET_SIZE} B"
            f" × {fps:.0f}/s ≈ {spec.PACKET_SIZE * fps:.0f} B/s　｜　ESP32：{serial_text}"
        ))
        spent = round((time.monotonic() - now) * 1000)
        root.after(max(1, core.REFRESH_MS - spent), update)

    present()
    root.after(core.REFRESH_MS, update)
    try:
        root.mainloop()
    finally:
        if link is not None:
            link.close()
