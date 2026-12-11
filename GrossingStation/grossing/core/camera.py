"""相機抽象層。

backend:
  simulated : 無相機時的展示模式（產生模擬組織影像，可測試變焦 / 對焦 / 拍照流程）
  opencv    : 一般 UVC USB 相機、HDMI 擷取卡、多數工業相機的 DirectShow 驅動
  pylon     : Basler ace 2 系列（pip install pypylon）
  （Allied Vision Vimba X / IDS peak / Sony Camera Remote SDK 可依 CameraBase 介面擴充）

變焦：有電動鏡頭時呼叫 LensController，否則用數位變焦（裁切原生像素，不會降低解析度/量測比例）。
自動對焦：鏡頭若支援對焦馬達，使用對比式 AF（Laplacian 變異數最大化）掃描對焦位置。
"""
from __future__ import annotations

import os
import time

import cv2
import numpy as np


def sharpness(img: np.ndarray) -> float:
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    h, w = g.shape
    roi = g[h // 4: 3 * h // 4, w // 4: 3 * w // 4]       # 以畫面中央為對焦區
    return float(cv2.Laplacian(roi, cv2.CV_64F).var())


class CameraBase:
    name = "base"
    MIN_ZOOM, MAX_ZOOM = 1.0, 6.0

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.zoom = 1.0
        self.focus_pos = 0.5          # 0..1，由鏡頭或模擬器使用
        self.has_focus_motor = False

    # --- 子類別實作 ---
    def open(self): ...
    def close(self): ...
    def _grab_raw(self, full: bool) -> np.ndarray: ...
    def _set_focus(self, pos: float): self.focus_pos = pos

    # --- 共用邏輯 ---
    def _apply_digital_zoom(self, img: np.ndarray) -> np.ndarray:
        if self.zoom <= 1.0:
            return img
        h, w = img.shape[:2]
        ch, cw = int(h / self.zoom), int(w / self.zoom)
        y, x = (h - ch) // 2, (w - cw) // 2
        return img[y:y + ch, x:x + cw]

    def preview(self) -> np.ndarray:
        img = self._apply_digital_zoom(self._grab_raw(full=False))
        h, w = img.shape[:2]
        scale = 1280 / max(w, 1)
        return cv2.resize(img, (1280, int(h * scale)), interpolation=cv2.INTER_AREA) if scale < 1 else img

    def capture(self) -> np.ndarray:
        return self._apply_digital_zoom(self._grab_raw(full=True))

    def zoom_by(self, factor: float) -> float:
        self.zoom = float(np.clip(self.zoom * factor, self.MIN_ZOOM, self.MAX_ZOOM))
        return self.zoom

    def autofocus(self, steps: int = 12) -> float:
        """對比式自動對焦：粗掃 + 細掃。回傳最佳對焦位置。"""
        if not self.has_focus_motor:
            return self.focus_pos

        def score(p):
            self._set_focus(p)
            time.sleep(0.01)
            return sharpness(self._grab_raw(full=False))

        coarse = np.linspace(0, 1, steps)
        best = max(coarse, key=score)
        span = 1 / steps
        fine = np.clip(np.linspace(best - span, best + span, 9), 0, 1)
        best = max(fine, key=score)
        self._set_focus(float(best))
        return float(best)


class SimulatedCamera(CameraBase):
    """模擬 25MP 相機（實際產生 5328x4608 影像），含模擬對焦模糊。"""
    name = "simulated"

    def open(self):
        rng = np.random.default_rng(7)
        W, H = self.cfg.get("width", 5328), self.cfg.get("height", 4608)
        base = np.full((H // 4, W // 4, 3), (205, 215, 225), np.uint8)       # 灰藍色取材板
        for i in range(0, base.shape[1], 50):                                # 刻度格線
            cv2.line(base, (i, 0), (i, base.shape[0]), (185, 195, 205), 1)
        cy, cx = base.shape[0] // 2, base.shape[1] // 2
        pts = np.array([[cx + int(300 * np.cos(a) * (1 + .25 * np.sin(3 * a))),
                         cy + int(220 * np.sin(a) * (1 + .2 * np.cos(5 * a)))]
                        for a in np.linspace(0, 2 * np.pi, 60)], np.int32)
        cv2.fillPoly(base, [pts], (120, 140, 200))                            # 組織
        for _ in range(500):
            x, y = rng.integers(cx - 260, cx + 260), rng.integers(cy - 180, cy + 180)
            if cv2.pointPolygonTest(pts, (int(x), int(y)), False) > 0:
                c = rng.integers(80, 170)
                cv2.circle(base, (int(x), int(y)), int(rng.integers(3, 14)), (int(c * .8), int(c * .9), int(c + 60)), -1)
        cv2.ellipse(base, (cx + 80, cy - 30), (90, 60), 20, 0, 360, (190, 205, 235), -1)   # 白色腫瘤區
        noise = rng.normal(0, 6, base.shape)
        self._small = np.clip(base + noise, 0, 255).astype(np.uint8)
        self._full = cv2.resize(self._small, (W, H), interpolation=cv2.INTER_CUBIC)
        self.has_focus_motor = True
        self.focus_pos, self._true_focus = 0.2, 0.63
        cv2.putText(self._full, "SIMULATED CAMERA", (80, 200), cv2.FONT_HERSHEY_SIMPLEX, 5, (90, 90, 90), 10)

    def _blur(self, img):
        k = int(abs(self.focus_pos - self._true_focus) * 40) * 2 + 1
        return cv2.GaussianBlur(img, (k, k), 0) if k > 1 else img

    def _grab_raw(self, full: bool):
        if full:
            return self._blur(self._full.copy())
        return self._blur(cv2.resize(self._full, (1332, 1152), interpolation=cv2.INTER_AREA))

    def close(self):
        pass


class OpenCVCamera(CameraBase):
    name = "opencv"

    def open(self):
        idx = self.cfg.get("device_index", 0)
        api = cv2.CAP_DSHOW if hasattr(cv2, "CAP_DSHOW") and os.name == "nt" else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(idx, api)
        if not self.cap.isOpened():
            raise RuntimeError(f"無法開啟相機 index={idx}")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.cfg.get("width", 5328))
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.cfg.get("height", 4608))
        self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 1)

    def _grab_raw(self, full):
        ok, frame = self.cap.read()
        if not ok:
            raise RuntimeError("相機讀取失敗")
        return frame

    def autofocus(self, steps=12):
        # UVC 相機若有硬體 AF：關閉再開啟以觸發一次對焦
        self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)
        self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 1)
        time.sleep(0.6)
        return self.focus_pos

    def close(self):
        self.cap.release()


class PylonCamera(CameraBase):
    """Basler ace 2（例如 a2A5328-15ucPRO，24.4MP / 15fps / USB3）。"""
    name = "pylon"

    def open(self):
        from pypylon import pylon  # 需安裝 Basler pylon + pip install pypylon
        self.pylon = pylon
        self.cam = pylon.InstantCamera(pylon.TlFactory.GetInstance().CreateFirstDevice())
        self.cam.Open()
        self.cam.PixelFormat.Value = "BayerRG8"
        self.conv = pylon.ImageFormatConverter()
        self.conv.OutputPixelFormat = pylon.PixelType_BGR8packed
        self.cam.StartGrabbing(pylon.GrabStrategy_LatestImageOnly)

    def _grab_raw(self, full):
        res = self.cam.RetrieveResult(2000, self.pylon.TimeoutHandling_ThrowException)
        try:
            return self.conv.Convert(res).GetArray().copy()
        finally:
            res.Release()

    def close(self):
        self.cam.StopGrabbing()
        self.cam.Close()


class LensConnectMixin:
    """Computar LensConnect 電動變焦/對焦鏡頭控制（USB）。
    廠商提供 Windows DLL / 控制程式；取得 SDK 後在此實作 _set_focus 與 zoom_by 即可，
    其餘自動對焦流程沿用 CameraBase.autofocus()。"""


BACKENDS = {"simulated": SimulatedCamera, "opencv": OpenCVCamera, "pylon": PylonCamera}


def make_camera(cfg: dict) -> CameraBase:
    cls = BACKENDS.get(cfg["camera"]["backend"], SimulatedCamera)
    cam = cls(cfg["camera"])
    cam.open()
    return cam
