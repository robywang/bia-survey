"""本機 HTTP 介面，供病理追蹤系統驅動本工作站（只綁 127.0.0.1）。

    GET /open?pathology_no=S115-00123&chart_no=1234567   帶入病理號/病歷號並切換到該病例
    GET /capture?kind=specimen|cassette                  驅動拍照（檢體 / 包埋盒）並存檔
    GET /status                                          目前病例與照片數

追蹤系統也可以用命令列啟動：GrossingStation.exe --pathology S115-00123 --chart 1234567
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import QObject, Signal


class LocalAPI(QObject):
    open_case = Signal(str, str)
    capture = Signal(str)          # kind: specimen | cassette

    def __init__(self, port: int, status_fn):
        super().__init__()
        api = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, obj, code=200):
                body = json.dumps(obj, ensure_ascii=False).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                u = urlparse(self.path)
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                if u.path == "/open" and q.get("pathology_no"):
                    api.open_case.emit(q["pathology_no"], q.get("chart_no", ""))
                    self._send({"ok": True})
                elif u.path == "/capture":
                    api.capture.emit(q.get("kind", "specimen"))
                    self._send({"ok": True})
                elif u.path == "/status":
                    self._send(status_fn())
                else:
                    self._send({"ok": False, "error": "unknown endpoint"}, 404)

        self.server = ThreadingHTTPServer(("127.0.0.1", port), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
