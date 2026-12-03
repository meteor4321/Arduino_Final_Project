"""在本機 Qt 視窗執行與網頁共用的 Three.js 場景，接收現有 Python 音訊狀態。"""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time


def scene_config(spectrum, source, settings):
    mapping = {
        'roughness': 'GLASS_ROUGHNESS', 'ior': 'GLASS_IOR', 'depth': 'GLASS_DEPTH',
        'absorption': 'GLASS_ATTENUATION_DISTANCE', 'dispersion': 'GLASS_DISPERSION',
        'exposure': 'GLASS_EXPOSURE', 'emission': 'GLASS_EMISSION',
        'environment': 'GLASS_ENVIRONMENT', 'bevel': 'GLASS_BEVEL',
        'backdropLight': 'GLASS_BACKDROP_LIGHT', 'bodyEmission': 'GLASS_BODY_EMISSION',
        'bloomStrength': 'BLOOM_STRENGTH', 'bloomRadius': 'BLOOM_RADIUS',
        'bloomThreshold': 'BLOOM_THRESHOLD', 'yaw': 'GLASS_CAMERA_YAW',
        'pitch': 'GLASS_CAMERA_PITCH', 'floorReflection': 'GLASS_FLOOR_REFLECTION',
        'floorFade': 'GLASS_FLOOR_FADE', 'floorRoughness': 'GLASS_FLOOR_ROUGHNESS',
        'floorLength': 'GLASS_FLOOR_LENGTH',
        'trailOpacity': 'TRAIL_OPACITY', 'trailPower': 'TRAIL_FADE_POWER',
        'trailGain': 'GLASS_TRAIL_GAIN', 'maxHeightRatio': 'MAX_HEIGHT_RATIO',
        'renderScale': 'GLASS_RENDER_SCALE',
    }
    return {
        'source': source,
        'colors': settings.BAR_COLORS,
        'background': settings.BACKGROUND_RGB,
        'labels': [settings.frequency_label((a*b)**.5)
                   for a, b in zip(spectrum.edges[:-1], spectrum.edges[1:])],
        'settings': {key: getattr(settings, name) for key, name in mapping.items()},
    }


def start_asset_server(config):
    """僅服務原型資產目錄，綁定 loopback 的隨機連接埠，退出時由呼叫端關閉。"""
    root = Path(__file__).resolve().parent / 'glass-prototype'
    if not (root / 'node_modules/three/build/three.module.js').is_file():
        raise RuntimeError('缺少 Three.js 本機套件，請先在 glass-prototype 目錄執行 npm ci。')
    payload = json.dumps(config, ensure_ascii=False, allow_nan=False).encode('utf-8')

    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path == '/config.json':
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            else:
                super().do_GET()

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(root)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def show_webgl_chart(spectrum, source, blocks, tone_levels, settings):
    from PySide6.QtCore import QCoreApplication, Qt, QTimer, QUrl
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QApplication
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
    from PySide6.QtWebEngineWidgets import QWebEngineView

    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication.instance() or QApplication([])
    app.setApplicationName('Spectrum Glass')

    class Page(QWebEnginePage):
        def javaScriptConsoleMessage(self, level, message, line, source_id):
            if 'SPECTRUM_READY' in message or level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
                print(f'WebGL：{message}', flush=True)

    server, thread = start_asset_server(scene_config(spectrum, source, settings))
    view = QWebEngineView()
    # 使用記憶體 profile，不寫入使用者瀏覽紀錄、cookies 或磁碟快取。
    profile = QWebEngineProfile(view)
    page = Page(profile, view)
    page.setBackgroundColor(QColor(*settings.BACKGROUND_RGB))
    view.setPage(page)
    view.setWindowTitle('16 柱頻譜 — 物理玻璃 / Three.js')
    view.resize(1180, 720)
    view.setMinimumSize(680, 400)
    levels = spectrum.silence if tone_levels is None else tone_levels
    state = settings.DisplaySmoother(spectrum.np, levels)
    state.update(levels, 0)
    last_block = last_update = time.monotonic()
    pending = False
    loaded = False

    def loaded_page(ok):
        nonlocal loaded
        loaded = ok
        if not ok:
            print('無法載入本機玻璃場景。', flush=True)

    def sent(_result):
        nonlocal pending
        pending = False

    def update():
        nonlocal levels, last_block, last_update, pending
        now = time.monotonic()
        if tone_levels is None:
            count = len(blocks)
            if count:
                for _ in range(count):
                    levels = spectrum.push(blocks.popleft())
                last_block = now
            elif levels is not spectrum.silence and now - last_block > .25:
                spectrum.samples.fill(0)
                levels = spectrum.silence
        state.update(levels, max(0, now-last_update))
        last_update = now
        if pending or not loaded:
            return
        np = spectrum.np
        data = {
            'bars': np.clip((state.levels-settings.MIN_DB)/(settings.MAX_DB-settings.MIN_DB), 0, 1).tolist(),
            'trails': state.trails.tolist(), 'highlights': state.highlights.tolist(),
            'peak': None if state.peak is None else int(state.peak),
        }
        # 同時最多一筆 IPC；忙碌時保留最新狀態，不累積過期畫面。
        pending = True
        # 回傳明確字串；部分 Qt 版本不會對 undefined 的 JS 結果呼叫 callback。
        page.runJavaScript('window.spectrumInput?.(' + json.dumps(data, allow_nan=False) + '); "sent"', sent)

    timer = QTimer(view)
    timer.setTimerType(Qt.TimerType.PreciseTimer)
    timer.timeout.connect(update)
    page.loadFinished.connect(loaded_page)
    view.load(QUrl(f'http://127.0.0.1:{server.server_port}/desktop.html'))
    view.show()
    timer.start(settings.REFRESH_MS)
    print('GPU 預覽：Three.js MeshPhysicalMaterial / Qt WebEngine（共用網頁材質）', flush=True)
    try:
        app.exec()
    finally:
        timer.stop()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        page.deleteLater()
        app.processEvents()
        view.close()
