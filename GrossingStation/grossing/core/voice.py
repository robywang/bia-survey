"""語音輸入。

windows : 呼叫 Windows 11 內建「語音輸入」(Win+H)，支援中文 / 英文混合，免額外授權，
          文字直接輸入到目前游標所在的文字框（外觀描述欄）。
vosk    : 離線語音辨識（pip install vosk sounddevice，並下載中文模型），辨識結果以 signal 回傳。
"""
from __future__ import annotations

import json
import os
import threading

from PySide6.QtCore import QObject, Signal


class VoiceInput(QObject):
    text_ready = Signal(str)
    status = Signal(str)

    def __init__(self, cfg: dict):
        super().__init__()
        self.cfg = cfg["voice"]
        self._running = False

    def toggle(self):
        backend = self.cfg.get("backend", "windows")
        if backend == "windows":
            self._windows_dictation()
        elif backend == "vosk":
            self._running = not self._running
            if self._running:
                threading.Thread(target=self._vosk_loop, daemon=True).start()
            self.status.emit("語音辨識中…" if self._running else "語音辨識已停止")
        else:
            self.status.emit("未啟用語音輸入")

    def _windows_dictation(self):
        if os.name != "nt":
            self.status.emit("Windows 語音輸入僅在 Windows 上可用")
            return
        import ctypes
        u = ctypes.windll.user32
        VK_LWIN, VK_H, UP = 0x5B, 0x48, 0x0002
        u.keybd_event(VK_LWIN, 0, 0, 0); u.keybd_event(VK_H, 0, 0, 0)
        u.keybd_event(VK_H, 0, UP, 0); u.keybd_event(VK_LWIN, 0, UP, 0)
        self.status.emit("已開啟 Windows 語音輸入（Win+H），請對麥克風說話")

    def _vosk_loop(self):
        try:
            import sounddevice as sd
            from vosk import KaldiRecognizer, Model
        except ImportError:
            self.status.emit("請先安裝 vosk 與 sounddevice")
            self._running = False
            return
        rec = KaldiRecognizer(Model(self.cfg["vosk_model_dir"]), 16000)
        with sd.RawInputStream(samplerate=16000, blocksize=8000, dtype="int16", channels=1) as stream:
            while self._running:
                data, _ = stream.read(4000)
                if rec.AcceptWaveform(bytes(data)):
                    txt = json.loads(rec.Result()).get("text", "").replace(" ", "")
                    if txt:
                        self.text_ready.emit(txt)
