"""數位檢體處理台 Digital Grossing Station — 程式進入點。

    python main.py                                   一般啟動
    python main.py --pathology S115-00123 --chart 1234567   由追蹤系統帶入病例
"""
import argparse
import sys
import traceback
from datetime import datetime

__version__ = "1.0.0"

from PySide6.QtWidgets import QApplication, QMessageBox

from grossing.core.camera import SimulatedCamera, make_camera
from grossing.core.config import load_config
from grossing.core.lis import make_lis
from grossing.core.local_api import LocalAPI
from grossing.core.storage import Storage
from grossing.core.voice import VoiceInput
from grossing.ui.camera_worker import CameraWorker
from grossing.ui.main_window import MainWindow


def _excepthook(exc_type, exc, tb):
    """未預期錯誤寫入 data/logs/error.log 並跳出提示（pythonw 執行時沒有主控台）。"""
    from grossing.core.config import ROOT
    log_dir = ROOT / "data" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    with open(log_dir / "error.log", "a", encoding="utf-8") as f:
        f.write(f"\n===== {datetime.now():%Y-%m-%d %H:%M:%S} v{__version__} =====\n{text}")
    try:
        if QApplication.instance():
            QMessageBox.critical(None, "程式錯誤", f"{exc}\n\n詳細內容已寫入 {log_dir / 'error.log'}")
    except Exception:  # noqa: BLE001
        pass


def main():
    sys.excepthook = _excepthook
    ap = argparse.ArgumentParser()
    ap.add_argument("--pathology")
    ap.add_argument("--chart", default="")
    args = ap.parse_args()

    app = QApplication(sys.argv)
    cfg = load_config()
    storage = Storage(cfg.path("data_dir") / "grossing.db")
    try:
        cam = make_camera(cfg)
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(None, "相機", f"相機開啟失敗，改用模擬相機：\n{e}")
        cam = SimulatedCamera(cfg["camera"]); cam.open()
    worker = CameraWorker(cam, cfg["camera"]["preview_fps"], cfg["camera"]["jpeg_quality"],
                          cfg["lens"].get("autofocus_on_capture", True))
    win = MainWindow(cfg, storage, make_lis(cfg), worker, VoiceInput(cfg))
    try:
        api = LocalAPI(cfg.get("local_api_port", 8765), win.status_dict)
        api.open_case.connect(win.open_external)
        api.capture.connect(win.capture_kind_request)
    except OSError as e:
        win.statusBar().showMessage(f"本機 API 未啟動：{e}", 8000)
    worker.start()
    win.showMaximized()
    if args.pathology:
        win.open_external(args.pathology, args.chart)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
