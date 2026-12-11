"""相機執行緒：預覽、拍照存檔、變焦、自動對焦都在同一條執行緒內排隊執行，避免 UI 卡頓。"""
from __future__ import annotations

import queue
import time

import cv2
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage


def to_qimage(bgr) -> QImage:
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    h, w = rgb.shape[:2]
    return QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()


class CameraWorker(QThread):
    frame = Signal(QImage)
    captured = Signal(str, int, int)      # path, width, height
    info = Signal(str)
    error = Signal(str)

    def __init__(self, camera, fps: int = 15, jpeg_quality: int = 95, af_on_capture: bool = True):
        super().__init__()
        self.cam, self.fps, self.q = camera, fps, queue.Queue()
        self.jpeg_quality, self.af_on_capture = jpeg_quality, af_on_capture
        self._run = True
        self.measured_fps = 0.0

    def request(self, cmd: str, arg=None):
        self.q.put((cmd, arg))

    def stop(self):
        self._run = False
        self.wait(2000)

    def run(self):
        period, last, n, t0 = 1 / self.fps, 0.0, 0, time.time()
        while self._run:
            try:
                while True:
                    cmd, arg = self.q.get_nowait()
                    self._handle(cmd, arg)
            except queue.Empty:
                pass
            now = time.time()
            if now - last >= period:
                last = now
                try:
                    self.frame.emit(to_qimage(self.cam.preview()))
                    n += 1
                except Exception as e:  # noqa: BLE001
                    self.error.emit(str(e))
                    time.sleep(1)
                if now - t0 >= 2:
                    self.measured_fps, n, t0 = n / (now - t0), 0, now
            else:
                time.sleep(0.003)
        self.cam.close()

    def _handle(self, cmd, arg):
        try:
            if cmd == "zoom":
                z = self.cam.zoom_by(arg)
                self.info.emit(f"變焦 {z:.1f}x")
            elif cmd == "af":
                self.info.emit("自動對焦中…")
                pos = self.cam.autofocus()
                self.info.emit(f"對焦完成 ({pos:.2f})")
            elif cmd == "capture":
                if self.af_on_capture and self.cam.has_focus_motor:
                    self.cam.autofocus(steps=8)
                img = self.cam.capture()
                ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality])
                with open(arg, "wb") as f:          # 支援含中文的 Windows 路徑
                    f.write(buf.tobytes())
                self.captured.emit(arg, img.shape[1], img.shape[0])
        except Exception as e:  # noqa: BLE001
            self.error.emit(f"{cmd} 失敗：{e}")
