"""ModernGL 本機頻譜預覽；音訊與動態狀態由原程式提供。"""

import time

VERTEX_SHADER = """#version 330
void main() {
    vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

FRAGMENT_SHADER = """#version 330
uniform vec2 size;
uniform vec2 framebuffer;
uniform float bars[16];
uniform float trails[16];
uniform float highlights[16];
uniform vec3 colors[16];
uniform vec3 background;
uniform vec3 peak_color;
uniform bool glass_enabled;
uniform vec4 glass; // opacity, reflection strength, position, half width
uniform vec4 glass_edges; // side width, side strength, top width, top strength
uniform vec4 style; // max height, gap, glow radius, glow strength
uniform vec2 trail_style; // opacity, fade power
out vec4 frag;
void main() {
    vec2 p = gl_FragCoord.xy / framebuffer * size;
    p.y = size.y - p.y;
    float bottom = size.y - 58.0;
    float height = max(0.0, bottom - 48.0);
    float slot = (size.x - 36.0) / 16.0;
    vec3 color = background;
    if (slot <= 0.0 || height <= 0.0 || p.y >= bottom) {
        frag = vec4(color, 1.0); return;
    }
    float inset = min(style.y / 2.0, slot / 4.0);
    int band = int(floor((p.x - 18.0) / slot));
    // 主柱完全不透明，先輸出材質，省略會被遮住的光暈及殘影。
    if (band >= 0 && band < 16 && bars[band] > 0.0) {
        float x1 = 18.0 + slot * float(band) + inset;
        float x2 = x1 + slot - 2.0 * inset;
        float top = bottom - bars[band] * style.x * height;
        if (p.y >= top && p.x >= x1 && p.x < x2) {
            vec3 body = mix(colors[band], peak_color, highlights[band]);
            if (glass_enabled) {
                float width = x2 - x1;
                float depth = p.y - top;
                float vertical = depth / (bottom - top);
                float reflection = clamp(1.0 - abs((p.x - x1) / width - glass.z) / max(glass.w, 0.001), 0.0, 1.0);
                reflection = reflection * reflection * (3.0 - 2.0 * reflection) * glass.y;
                float edge = glass_edges.x > 0.0 ? glass_edges.y * clamp(
                    1.0 - min(p.x - x1, x2 - p.x) / glass_edges.x, 0.0, 1.0) : 0.0;
                float rim = glass_edges.z > 0.0 ? glass_edges.w * clamp(
                    1.0 - depth / glass_edges.z, 0.0, 1.0) : 0.0;
                float light = 1.0 - (1.0 - reflection * (1.0 - 0.15 * vertical)) * (1.0 - edge) * (1.0 - rim);
                body = mix(mix(background, body, glass.x), vec3(1.0), light);
            }
            frag = vec4(body, 1.0);
            return;
        }
    }
    float radius = max(style.z, 0.001);
    // 每個像素只需處理附近柱子的光暈，避免遍歷全畫面各頻帶。
    int first = max(0, int(floor((p.x - 18.0 - radius) / slot)));
    int last = min(15, int(floor((p.x - 18.0 + radius) / slot)));
    for (int i = first; i <= last && style.z > 0.0; i++) {
        if (bars[i] <= 0.0) continue;
        float x1 = 18.0 + slot * float(i) + inset;
        float x2 = x1 + slot - 2.0 * inset;
        float top = bottom - bars[i] * style.x * height;
        float dx = max(max(x1 - p.x, p.x - x2), 0.0);
        float dy = max(top - p.y, 0.0);
        float distance = length(vec2(dx, dy));
        float strength = mix(style.w, 1.0, highlights[i]);
        float normalized_distance = distance / radius;
        float alpha = 0.65 * strength * exp(-3.0 * normalized_distance * normalized_distance);
        alpha *= clamp(1.0 - distance / radius, 0.0, 1.0);
        color = mix(color, mix(colors[i], peak_color, highlights[i]), alpha);
    }
    if (band >= 0 && band < 16) {
        float x1 = 18.0 + slot * float(band) + inset;
        float x2 = x1 + slot - 2.0 * inset;
        float trail_height = trails[band] * style.x * height;
        if (trail_height >= 1.0) {
            float progress = clamp((p.y - (bottom - trail_height)) / trail_height, 0.0, 1.0);
            float edge = clamp(min(p.x - x1, x2 - p.x) / 2.0, 0.0, 1.0);
            float alpha = trail_style.x * pow(progress, trail_style.y) * edge;
            color = mix(color, colors[band], alpha);
        }
    }
    frag = vec4(color, 1.0);
}
"""


class FlatGpuRenderer:
    def __init__(self, ctx, np, settings):
        self.ctx, self.np, self.settings = ctx, np, settings
        self.program = ctx.program(vertex_shader=VERTEX_SHADER, fragment_shader=FRAGMENT_SHADER)
        self.vao = ctx.vertex_array(self.program, [])
        self.program["colors"].write((np.asarray(settings.BAR_COLORS, dtype="f4") / 255).tobytes())
        self.program["background"].value = tuple(c / 255 for c in settings.BACKGROUND_RGB)
        self.program["peak_color"].value = tuple(c / 255 for c in settings.PEAK_RGB)
        self.program["glass_enabled"].value = settings.BAR_GLASS_ENABLED
        self.program["glass"].value = (
            settings.GLASS_OPACITY, settings.GLASS_REFLECTION_STRENGTH,
            settings.GLASS_REFLECTION_POSITION, settings.GLASS_REFLECTION_WIDTH,
        )
        self.program["glass_edges"].value = (
            settings.GLASS_EDGE_PX, settings.GLASS_EDGE_STRENGTH,
            settings.GLASS_TOP_PX, settings.GLASS_TOP_STRENGTH,
        )
        self.program["style"].value = (settings.MAX_HEIGHT_RATIO, settings.BAR_GAP_PX,
                                       settings.BAR_GLOW_RADIUS_PX, settings.BAR_GLOW_STRENGTH)
        self.program["trail_style"].value = (settings.TRAIL_OPACITY, settings.TRAIL_FADE_POWER)

    def draw(self, size, framebuffer, state):
        s, np = self.settings, self.np
        self.ctx.viewport = (0, 0, *framebuffer)
        self.program["size"].value = size
        self.program["framebuffer"].value = framebuffer
        fractions = np.clip((state.levels - s.MIN_DB) / (s.MAX_DB - s.MIN_DB), 0, 1)
        for name, values in (("bars", fractions), ("trails", state.trails),
                             ("highlights", state.highlights)):
            self.program[name].write(np.asarray(values, dtype="f4").tobytes())
        self.vao.render(vertices=3)

    def release(self):
        self.vao.release()
        self.program.release()


class GpuRenderer:
    """玻璃使用 HDR 立體管線；關閉玻璃可回到原本的實心繪圖。"""

    def __init__(self, ctx, np, settings):
        if settings.BAR_GLASS_ENABLED:
            from spectrum_glass import GlassRenderer
            self.renderer = GlassRenderer(ctx, np, settings)
        else:
            self.renderer = FlatGpuRenderer(ctx, np, settings)

    def draw(self, size, framebuffer, state):
        self.renderer.draw(size, framebuffer, state)

    def release(self):
        self.renderer.release()


def show_gpu_chart(spectrum, source, blocks, tone_levels, settings):
    import moderngl
    import pyglet

    pyglet.options["shadow_window"] = False
    config = pyglet.gl.Config(double_buffer=True, major_version=3, minor_version=3)
    initial_size = (1180, 680) if settings.BAR_GLASS_ENABLED else (860, 400)
    window = pyglet.window.Window(*initial_size, caption="16 柱頻譜 — GPU", resizable=True,
                                   config=config, vsync=True)
    window.set_minimum_size(680, 290)
    renderer = None
    try:
        ctx = moderngl.create_context(require=330)
        renderer = GpuRenderer(ctx, spectrum.np, settings)
        print(f"GPU 預覽：{ctx.info['GL_RENDERER']}")
        levels = spectrum.silence if tone_levels is None else tone_levels
        state = settings.DisplaySmoother(spectrum.np, levels)
        state.update(levels, 0)
        last_block = last_update = time.monotonic()
        labels = [pyglet.text.Label(settings.frequency_label((a*b)**.5),
                                    anchor_x="center", font_size=10, color=(168,187,202,255))
                  for a,b in zip(spectrum.edges[:-1], spectrum.edges[1:])]
        header = pyglet.text.Label(source, x=18, anchor_y="top", font_size=11)
        footer = pyglet.text.Label("", x=18, y=10, font_size=10, color=(168,187,202,255))
        fps = pyglet.window.FPSDisplay(window)
        fps.label.font_size = 14
        fps.label.weight = "bold"
        fps.label.color = (240, 255, 245, 255)
        fps.label.anchor_x, fps.label.anchor_y = "right", "top"
        fps_panel = pyglet.shapes.Rectangle(0, 0, 136, 36, color=(12, 20, 28))

        def update(_dt):
            nonlocal levels, last_block, last_update
            now = time.monotonic()
            if tone_levels is None:
                pending = len(blocks)
                if pending:
                    for _ in range(pending):
                        levels = spectrum.push(blocks.popleft())
                    last_block = now
                elif levels is not spectrum.silence and now-last_block > .25:
                    spectrum.samples.fill(0)
                    levels = spectrum.silence
            state.update(levels, max(0, now-last_update))
            last_update = now

        @window.event
        def on_close():
            # 先離開迴圈，等 finally 釋放 GPU 資源後再關閉 context。
            pyglet.app.exit()
            return pyglet.event.EVENT_HANDLED

        @window.event
        def on_draw():
            ctx.screen.use()
            ctx.disable(moderngl.BLEND | moderngl.DEPTH_TEST | moderngl.CULL_FACE)
            renderer.draw((window.width, window.height), window.get_framebuffer_size(), state)
            header.y = window.height - 12
            header.draw()
            if settings.BAR_GLASS_ENABLED:
                from spectrum_glass import band_label_positions
                positions = band_label_positions((window.width, window.height), settings)
            else:
                positions = [(18 + (window.width-36)/settings.BAND_COUNT*(i+.5), 42)
                             for i in range(settings.BAND_COUNT)]
            for i,label in enumerate(labels):
                label.x, label.y = positions[i]
                label.draw()
            if state.peak is None:
                footer.text = "目前無明顯訊號"
            else:
                lo,hi = spectrum.edges[state.peak:state.peak+2]
                footer.text = f"最強頻帶 #{state.peak+1}  {lo:.0f}–{hi:.0f} Hz"
            footer.draw()
            fps_panel.x = window.width - fps_panel.width - 10
            fps_panel.y = window.height - fps_panel.height - 6
            fps_panel.draw()
            fps.label.x, fps.label.y = window.width - 20, window.height - 12
            fps.draw()

        pyglet.clock.schedule_interval(update, settings.REFRESH_MS / 1000)
        try:
            pyglet.app.run(interval=settings.REFRESH_MS / 1000)
        finally:
            pyglet.clock.unschedule(update)
    finally:
        if renderer is not None:
            window.switch_to()
            renderer.release()
        window.close()
