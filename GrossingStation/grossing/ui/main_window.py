"""主視窗：條碼綁定 → 拍照 → 繪圖標註 → 外觀描述 → 包埋盒 → 回傳病理系統。"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog,
                               QDialogButtonBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
                               QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QSpinBox, QSplitter,
                               QTableWidget, QTableWidgetItem, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from ..core.lis import LISError, export_case
from .annotation import TOOLS, AnnotationView, next_stamp
from .organ_templates import list_templates, load_template

TOOL_LABELS = {"select": "選取", "line": "直線", "arrow": "箭頭", "ellipse": "圓形", "rect": "方框", "pen": "自由筆",
               "stamp": "戳章", "text": "文字", "measure": "量測", "eraser": "橡皮擦"}

STYLE = """
QWidget { font-size: 15px; }
QPushButton, QToolButton { min-height: 40px; padding: 4px 12px; border-radius: 6px; background: #eef1f5;
                           border: 1px solid #c6ccd5; }
QPushButton:hover, QToolButton:hover { background: #e1e7ef; }
QToolButton:checked { background: #1565c0; color: white; border-color: #0d47a1; }
QPushButton#primary { background: #1565c0; color: white; font-weight: bold; border-color: #0d47a1; }
QPushButton#capture { background: #c62828; color: white; font-size: 20px; font-weight: bold; min-height: 56px; }
QLineEdit#barcode { font-size: 22px; min-height: 44px; padding: 0 10px; border: 2px solid #1565c0; border-radius: 6px; }
QLabel#banner { background: #0d2c54; color: white; padding: 8px 14px; border-radius: 6px; font-size: 17px; }
QLabel.chip { background: #e3f2fd; border-radius: 10px; padding: 3px 10px; }
QTabBar::tab { min-height: 36px; padding: 0 16px; }
"""


class TemplateManager(QDialog):
    """病理外觀報告範本：分類、關鍵字、內容維護。"""

    def __init__(self, storage, parent=None):
        super().__init__(parent)
        self.s = storage
        self.setWindowTitle("外觀報告範本設定")
        self.resize(900, 560)
        self.list = QListWidget()
        self.cat, self.title, self.kw, self.body = QComboBox(), QLineEdit(), QLineEdit(), QPlainTextEdit()
        self.cat.setEditable(True)
        self.kw.setPlaceholderText("以逗號分隔，例如：breast,乳房,lumpectomy")
        form = QFormLayout()
        form.addRow("分類", self.cat); form.addRow("名稱", self.title); form.addRow("關鍵字", self.kw)
        form.addRow("內容（可用 {site} 代入部位）", self.body)
        btns = QHBoxLayout()
        for t, fn in (("新增", self.new), ("儲存", self.save), ("刪除", self.delete)):
            b = QPushButton(t); b.clicked.connect(fn); btns.addWidget(b)
        right = QVBoxLayout(); right.addLayout(form); right.addLayout(btns)
        lay = QHBoxLayout(self); lay.addWidget(self.list, 1); lay.addLayout(right, 2)
        self.list.currentItemChanged.connect(self.show_item)
        self.tid = None
        self.reload()

    def reload(self):
        self.list.clear()
        self.cat.clear(); self.cat.addItems(self.s.template_categories())
        for t in self.s.templates():
            it = QListWidgetItem(f"[{t['category']}] {t['title']}")
            it.setData(Qt.UserRole, dict(t))
            self.list.addItem(it)

    def show_item(self, it):
        if not it:
            return
        t = it.data(Qt.UserRole)
        self.tid = t["id"]
        self.cat.setCurrentText(t["category"]); self.title.setText(t["title"])
        self.kw.setText(t["keywords"]); self.body.setPlainText(t["body"])

    def new(self):
        self.tid = None
        self.title.clear(); self.kw.clear(); self.body.clear()

    def save(self):
        if not self.title.text().strip() or not self.cat.currentText().strip():
            return QMessageBox.warning(self, "範本", "請輸入分類與名稱")
        self.s.save_template(self.tid, self.cat.currentText().strip(), self.title.text().strip(),
                             self.body.toPlainText(), self.kw.text().strip())
        self.reload()

    def delete(self):
        if self.tid and QMessageBox.question(self, "刪除", "確定刪除此範本？") == QMessageBox.Yes:
            self.s.delete_template(self.tid)
            self.new(); self.reload()


class MainWindow(QMainWindow):
    def __init__(self, cfg, storage, lis, camera_worker, voice):
        super().__init__()
        self.cfg, self.s, self.lis, self.camw, self.voice = cfg, storage, lis, camera_worker, voice
        self.case = None                    # 目前病例 (sqlite Row)
        self.current_image_id = None        # 正在標註的影像
        self._pending = {}                  # 拍照中：path → (病理號, 類別)
        self.image_dir = cfg.path("image_export_dir")
        self.outbox = cfg.path("report_export_dir")
        self.organ_dir = cfg.path("data_dir") / "organ_templates"
        self.setWindowTitle(f"數位檢體處理台 Digital Grossing Station — {cfg['station_name']}")
        self.setWindowIcon(QIcon(str(Path(__file__).resolve().parents[1] / "app.ico")))
        self.setStyleSheet(STYLE)
        self._build()
        self._bind_pedal()
        self.camw.frame.connect(self.on_frame)
        self.camw.captured.connect(self.on_captured)
        self.camw.info.connect(lambda m: self.statusBar().showMessage(m, 4000))
        self.camw.error.connect(lambda m: self.statusBar().showMessage("⚠ " + m, 8000))
        self.voice.text_ready.connect(lambda t: self.gross.insertPlainText(t))
        self.voice.status.connect(lambda m: self.statusBar().showMessage(m, 5000))
        self.fps_timer = QTimer(self, interval=1000, timeout=self._show_fps)
        self.fps_timer.start()
        self.refresh_worklist()
        self.set_capture_kind("specimen")
        self.set_case_enabled(False)
        self.barcode.setFocus()

    # ================================================================ UI
    def _build(self):
        central = QWidget()
        root = QVBoxLayout(central)

        # --- 頂部：條碼 + 病患資訊
        top = QHBoxLayout()
        self.barcode = QLineEdit(objectName="barcode", placeholderText="掃描檢體條碼 / 輸入病理號後按 Enter")
        self.barcode.returnPressed.connect(self.on_scan)
        top.addWidget(QLabel("檢體條碼"))
        top.addWidget(self.barcode, 2)
        self.banner = QLabel("尚未選擇病例", objectName="banner")
        top.addWidget(self.banner, 5)
        root.addLayout(top)
        chips = QHBoxLayout()
        self.chip_tubes, self.chip_sign, self.chip_review, self.chip_sent = (QLabel() for _ in range(4))
        for c in (self.chip_tubes, self.chip_sign, self.chip_review, self.chip_sent):
            c.setProperty("class", "chip"); chips.addWidget(c)
        chips.addStretch()
        root.addLayout(chips)

        split = QSplitter(Qt.Horizontal)
        split.addWidget(self._left_panel())
        split.addWidget(self._center_panel())
        split.addWidget(self._right_panel())
        split.setSizes([330, 1000, 460])
        root.addWidget(split, 1)

        bottom = QHBoxLayout()
        self.btn_send = QPushButton("✔ 完成並回傳病理報告系統", objectName="primary")
        self.btn_send.clicked.connect(self.send_case)
        bottom.addStretch(); bottom.addWidget(self.btn_send)
        root.addLayout(bottom)
        self.setCentralWidget(central)

        m = self.menuBar()
        f = m.addMenu("設定")
        f.addAction("外觀報告範本設定…", self.manage_templates)
        f.addAction("量尺校正（選取一條量測線）…", self.calibrate)
        f.addAction("選擇拍照相片資料夾…", self.choose_photo_root)
        f.addAction("開啟拍照相片資料夾", lambda: self._open_folder(self.image_dir))
        f.addAction("開啟回傳資料夾", lambda: self._open_folder(self.outbox))
        h = m.addMenu("說明")
        h.addAction("踏板 / 快捷鍵", lambda: QMessageBox.information(
            self, "踏板", f"拍照：{self.cfg['pedal']['capture']}\n放大：{self.cfg['pedal']['zoom_in']}\n"
                         f"縮小：{self.cfg['pedal']['zoom_out']}\n\n鍵盤替代：F5 拍照、F6 放大、F7 縮小、F8 語音、F9 切換檢體/包埋盒"))

    def _left_panel(self):
        tabs = QTabWidget()
        w = QWidget(); v = QVBoxLayout(w)
        self.wl_today = QCheckBox("只顯示今日"); self.wl_today.setChecked(True)
        self.wl_today.toggled.connect(self.refresh_worklist)
        v.addWidget(self.wl_today)
        self.worklist = QTableWidget(0, 6)
        self.worklist.setHorizontalHeaderLabels(["病理號", "姓名", "管", "照", "盒", "狀態"])
        self.worklist.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.worklist.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.worklist.verticalHeader().hide()
        self.worklist.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.worklist.cellDoubleClicked.connect(lambda r, c: self.load_case(self.worklist.item(r, 0).text()))
        v.addWidget(self.worklist)
        tabs.addTab(w, "工作清單")
        self.history = QListWidget()
        tabs.addTab(self.history, f"近 {self.cfg['lis']['history_days']} 天病理")
        self.tubes = QListWidget()
        tabs.addTab(self.tubes, "檢體管")
        return tabs

    def _center_panel(self):
        self.center = QTabWidget()
        # --- 相機
        cam = QWidget(); v = QVBoxLayout(cam)
        self.preview = QLabel(alignment=Qt.AlignCenter)
        self.preview.setMinimumSize(640, 480)
        self.preview.setStyleSheet("background:#111;color:#aaa;")
        v.addWidget(self.preview, 1)
        row = QHBoxLayout()
        # 拍攝目標：檢體 / 包埋盒（踏板拍照時依目前選擇存到對應照片框）
        self.capture_kind = "specimen"
        self.btn_kind_spec = QToolButton(text="拍攝：檢體", checkable=True, checked=True)
        self.btn_kind_cass = QToolButton(text="拍攝：包埋盒", checkable=True)
        kind_group = QButtonGroup(self)
        for b, k in ((self.btn_kind_spec, "specimen"), (self.btn_kind_cass, "cassette")):
            b.setMinimumWidth(120)
            kind_group.addButton(b)
            b.clicked.connect(lambda _=False, k=k: self.set_capture_kind(k))
            row.addWidget(b)
        self.btn_capture = QPushButton("📷 拍照 (踏板左)", objectName="capture")
        self.btn_capture.clicked.connect(self.capture)
        b_in, b_out, b_af = QPushButton("＋ 放大"), QPushButton("－ 縮小"), QPushButton("自動對焦")
        b_in.clicked.connect(lambda: self.zoom(1.25)); b_out.clicked.connect(lambda: self.zoom(0.8))
        b_af.clicked.connect(lambda: self.camw.request("af"))
        self.fps_label = QLabel()
        for b in (self.btn_capture, b_in, b_out, b_af):
            row.addWidget(b)
        row.addWidget(self.fps_label)
        v.addLayout(row)
        # --- 兩個照片框：檢體照片 / 包埋盒照片
        frames = QHBoxLayout()
        self.frames = {}
        for kind, title, color in (("specimen", "檢體照片", "#c62828"), ("cassette", "病理號包埋盒照片", "#1565c0")):
            box = QGroupBox(title)
            box.setStyleSheet(f"QGroupBox {{ border: 3px solid {color}; border-radius: 8px; margin-top: 14px; "
                              f"font-weight: bold; }} QGroupBox::title {{ color: {color}; left: 10px; "
                              f"subcontrol-origin: margin; }}")
            bl = QVBoxLayout(box)
            lst = QListWidget()
            lst.setViewMode(QListWidget.IconMode)
            lst.setIconSize(QSize(140, 112))
            lst.setFixedHeight(165)
            lst.setFlow(QListWidget.LeftToRight)
            lst.setWrapping(False)
            lst.setProperty("kind", kind)
            lst.itemDoubleClicked.connect(lambda it: self.open_annotation(it.data(Qt.UserRole)))
            lst.itemClicked.connect(lambda _it, k=kind: self._focus_frame(k))
            bl.addWidget(lst)
            frames.addWidget(box)
            self.frames[kind] = (box, lst, title)
        v.addLayout(frames)
        trow = QHBoxLayout()
        b_edit, b_del = QPushButton("✎ 標註所選照片"), QPushButton("刪除所選照片")
        b_edit.clicked.connect(lambda: self._selected_photo() and self.open_annotation(self._selected_photo()))
        b_del.clicked.connect(self.delete_photo)
        b_folder = QPushButton("📂 開啟此病理號資料夾")
        b_folder.clicked.connect(lambda: self.case and self._open_folder(self.case_folder()))
        self.organ_combo = QComboBox(); self.organ_combo.addItems(list_templates(self.organ_dir))
        b_organ = QPushButton("以器官範本繪圖")
        b_organ.clicked.connect(self.new_from_template)
        for wdg in (b_edit, b_del, b_folder, QLabel("  器官範本："), self.organ_combo, b_organ):
            trow.addWidget(wdg)
        trow.addStretch()
        v.addLayout(trow)
        self.center.addTab(cam, "① 拍照")

        # --- 繪圖標註
        ann = QWidget(); v = QVBoxLayout(ann)
        tb = QHBoxLayout()
        self.tool_group = QButtonGroup(self)
        for t in TOOLS:
            b = QToolButton(text=TOOL_LABELS[t], checkable=True)
            b.clicked.connect(lambda _=False, t=t: self.canvas.set_tool(t))
            self.tool_group.addButton(b); tb.addWidget(b)
            if t == "select":
                b.setChecked(True)
        v.addLayout(tb)
        tb2 = QHBoxLayout()
        self.btn_color = QPushButton("顏色")
        self.btn_color.clicked.connect(self.pick_color)
        self.width_spin = QSpinBox(minimum=1, maximum=12, value=3)
        self.width_spin.valueChanged.connect(lambda v_: setattr(self.canvas, "width_level", v_))
        self.stamp_prefix = QComboBox(); self.stamp_prefix.setEditable(True)
        self.stamp_prefix.addItems([p + "1" for p in self.cfg["cassette_prefixes"]] + ["1", "A", "*"])
        self.stamp_prefix.currentTextChanged.connect(lambda t: setattr(self.canvas, "stamp_text", t))
        self.auto_inc = QCheckBox("戳章自動遞增"); self.auto_inc.setChecked(True)
        self.stamp_to_cass = QCheckBox("戳章自動建立包埋盒"); self.stamp_to_cass.setChecked(True)
        for wdg in (self.btn_color, QLabel("線寬"), self.width_spin, QLabel("戳章字"), self.stamp_prefix,
                    self.auto_inc, self.stamp_to_cass):
            tb2.addWidget(wdg)
        tb2.addStretch()
        for t, fn in (("↶ 復原", lambda: self.canvas.undo.undo()), ("↷ 重做", lambda: self.canvas.undo.redo()),
                      ("刪除物件", lambda: self.canvas.delete_selected()),
                      ("清除全部", lambda: self.canvas.clear_annotations()), ("符合視窗", lambda: self.canvas.fit()),
                      ("💾 儲存標註", self.save_annotation)):
            b = QPushButton(t); b.clicked.connect(fn); tb2.addWidget(b)
        v.addLayout(tb2)
        self.canvas = AnnotationView()
        self.canvas.px_per_mm = self.cfg["calibration"]["px_per_mm"]
        self.canvas.text_provider = lambda: QInputDialog.getText(self, "文字註解", "內容：")[0]
        self.canvas.stamp_used.connect(self.on_stamp_used)
        self.canvas.status.connect(lambda m: self.statusBar().showMessage(m, 3000))
        self._set_color(QColor("#e53935"))
        v.addWidget(self.canvas, 1)
        self.center.addTab(ann, "② 繪圖標註 (Gross Drawing)")
        return self.center

    def _right_panel(self):
        tabs = QTabWidget()
        # --- 外觀描述
        w = QWidget(); v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.tpl_cat = QComboBox(); self.tpl_kw = QLineEdit(placeholderText="關鍵字查找範本，例如 breast / 胃")
        self.tpl_cat.currentTextChanged.connect(self.refresh_templates)
        self.tpl_kw.textChanged.connect(self.refresh_templates)
        row.addWidget(self.tpl_cat); row.addWidget(self.tpl_kw)
        v.addLayout(row)
        self.tpl_list = QListWidget(); self.tpl_list.setMaximumHeight(150)
        self.tpl_list.itemDoubleClicked.connect(self.insert_template)
        v.addWidget(self.tpl_list)
        self.gross = QPlainTextEdit(placeholderText="外觀描述（Gross description）— 可語音輸入或雙擊上方範本帶入")
        self.gross.setFont(QFont("Consolas, Microsoft JhengHei", 13))
        v.addWidget(self.gross, 1)
        row = QHBoxLayout()
        b_voice = QPushButton("🎤 語音輸入 (F8)"); b_voice.clicked.connect(self.start_voice)
        b_save = QPushButton("儲存描述"); b_save.clicked.connect(self.save_gross)
        row.addWidget(b_voice); row.addWidget(b_save)
        v.addLayout(row)
        tabs.addTab(w, "外觀描述")
        self.refresh_template_cats()

        # --- 包埋盒
        w = QWidget(); v = QVBoxLayout(w)
        g = QGroupBox("剩餘檢體"); gl = QHBoxLayout(g)
        self.rb_all, self.rb_res = QRadioButton("檢體全包"), QRadioButton("有剩餘檢體")
        for rb in (self.rb_all, self.rb_res):
            rb.toggled.connect(self.save_residual); gl.addWidget(rb)
        v.addWidget(g)
        self.cass = QTableWidget(0, 4)
        self.cass.setHorizontalHeaderLabels(["盒號", "塊數", "脫鈣", "描述"])
        self.cass.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.cass.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.cass.itemChanged.connect(self.on_cass_edit)
        v.addWidget(self.cass, 1)
        grid = QGridLayout()
        btns = [("＋ 新增包埋盒", self.add_cassette), ("刪除包埋盒", self.delete_cassette),
                ("標記脫鈣", lambda: self.cass_event("脫鈣")), ("重脫鈣", lambda: self.cass_event("重脫鈣")),
                ("重脫水", lambda: self.cass_event("重脫水")), ("事件紀錄", self.show_cass_log)]
        for i, (t, fn) in enumerate(btns):
            b = QPushButton(t); b.clicked.connect(fn); grid.addWidget(b, i // 2, i % 2)
        v.addLayout(grid)
        self.cass_summary = QLabel()
        v.addWidget(self.cass_summary)
        tabs.addTab(w, "包埋盒")
        self.right_tabs = tabs
        return tabs

    def _bind_pedal(self):
        p = self.cfg["pedal"]
        for keys, fn in (((p["capture"], "F5"), self.capture),
                         ((p["zoom_in"], "F6"), lambda: self.zoom(1.25)),
                         ((p["zoom_out"], "F7"), lambda: self.zoom(0.8)),
                         (("F8",), self.start_voice),
                         (("F9",), lambda: self.set_capture_kind(
                             "cassette" if self.capture_kind == "specimen" else "specimen"))):
            for k in keys:
                sc = QShortcut(QKeySequence(k), self)
                sc.setContext(Qt.ApplicationShortcut)
                sc.activated.connect(fn)

    # ================================================================ 病例
    def on_scan(self):
        code = self.barcode.text().strip()
        self.barcode.clear()
        if not code:
            return
        try:
            info = self.lis.lookup(code)
        except LISError as e:
            return QMessageBox.critical(self, "LIS", str(e))
        self.s.upsert_case(info)
        self.s.bind_specimen(info["barcode"], info["pathology_no"], info["tube_no"], info["site"])
        self.load_case(info["pathology_no"])
        self.statusBar().showMessage(f"已綁定 {info['barcode']} → {info['pathology_no']} 第 {info['tube_no']} 管；"
                                     f"照片資料夾：{self.case_folder()}", 8000)

    def open_external(self, pathology_no, chart_no):
        """追蹤系統呼叫：帶入病理號 / 病歷號。"""
        if not self.s.get_case(pathology_no):
            try:
                info = self.lis.lookup(pathology_no)
            except LISError:
                info = {"pathology_no": pathology_no, "chart_no": chart_no}
            info["chart_no"] = chart_no or info.get("chart_no", "")
            self.s.upsert_case(info)
        self.load_case(pathology_no)
        self.raise_(); self.activateWindow()

    def load_case(self, pathology_no):
        self.case = self.s.get_case(pathology_no)
        if not self.case:
            return
        c = self.case
        self.banner.setText(f"病理號 <b>{c['pathology_no']}</b>　病歷號 {c['chart_no']}　<b>{c['name'] or ''}</b>　"
                            f"{c['sex'] or ''}/{c['age'] or ''}　部位：{c['site'] or ''}　{c['dept'] or ''}")
        self.gross.setPlainText(c["gross_text"] or "")
        self.rb_all.blockSignals(True); self.rb_res.blockSignals(True)
        self.rb_all.setChecked(c["residual"] == "全包"); self.rb_res.setChecked(c["residual"] == "有剩餘檢體")
        if not c["residual"]:
            for rb in (self.rb_all, self.rb_res):
                rb.setAutoExclusive(False); rb.setChecked(False); rb.setAutoExclusive(True)
        self.rb_all.blockSignals(False); self.rb_res.blockSignals(False)
        self.tpl_kw.setText((c["site"] or "").split(",")[0])
        self.refresh_status()
        self.refresh_thumbs()
        self.refresh_cassettes()
        self.history.clear()
        try:
            for h in self.lis.history(c["chart_no"], self.cfg["lis"]["history_days"]):
                self.history.addItem(f"{h['date']}  {h['pathology_no']}\n  {h['site']} — {h['diagnosis']}")
        except LISError as e:
            self.history.addItem(f"查詢失敗：{e}")
        if self.history.count() == 0:
            self.history.addItem("無近期病理紀錄")
        self.case_folder()                 # 以病理號建立相片資料夾（已存在則沿用）
        self.set_case_enabled(True)
        self.refresh_worklist()

    # ---- 相片資料夾：<拍照相片資料夾>/<病理號>/
    def case_folder(self, pathology_no: str | None = None) -> Path:
        pno = pathology_no or self.case["pathology_no"]
        safe = "".join("_" if ch in '<>:"/\\|?*' else ch for ch in pno).strip(" .")
        folder = self.image_dir / safe
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def choose_photo_root(self):
        from PySide6.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(self, "選擇拍照相片資料夾", str(self.image_dir))
        if d:
            self.cfg["image_export_dir"] = d
            self.cfg.save()
            self.image_dir = Path(d)
            if self.case:
                self.case_folder()
            self.statusBar().showMessage(f"拍照相片資料夾已設為 {d}", 6000)

    def _next_photo_path(self, kind: str) -> Path:
        c, folder = self.case, self.case_folder()
        pattern = self.cfg.get("photo_name_pattern", "{pathology_no}_{kind}_{seq:02d}.jpg")
        safe_pno = folder.name
        seq = 1
        while True:
            name = pattern.format(pathology_no=safe_pno, chart_no=c["chart_no"] or "", kind=kind, seq=seq,
                                  datetime=datetime.now().strftime("%Y%m%d_%H%M%S"))
            if not (folder / name).exists() and str(folder / name) not in self._pending:
                return folder / name
            seq += 1

    def refresh_status(self):
        c = self.s.get_case(self.case["pathology_no"])
        self.case = c
        specs = self.s.specimens(c["pathology_no"])
        self.chip_tubes.setText(f"共 {c['tube_total']} 管 / 已綁定 {len(specs)} 管")
        self.chip_sign.setText("已簽收" if c["signed_in"] else "未簽收")
        self.chip_review.setText(f"審核：{c['review_status']}")
        self.chip_sent.setText(f"已回傳 {c['sent_at']}" if c["sent_at"] else "尚未回傳")
        self.tubes.clear()
        for s_ in specs:
            self.tubes.addItem(f"第 {s_['tube_no']} 管  {s_['barcode']}\n  {s_['site']}  綁定 {s_['bound_at']}")

    def set_case_enabled(self, on):
        for w in (self.center, self.right_tabs, self.btn_send):
            w.setEnabled(on)

    def refresh_worklist(self):
        rows = self.s.worklist(datetime.now().strftime("%Y-%m-%d") if self.wl_today.isChecked() else None)
        self.worklist.setRowCount(len(rows))
        for i, r in enumerate(rows):
            status = "已回傳" if r["sent_at"] else ("處理中" if r["n_images"] or r["n_cass"] else "待處理")
            vals = [r["pathology_no"], r["name"] or "", f"{r['tube_bound']}/{r['tube_total']}", str(r["n_images"]),
                    str(r["n_cass"]), status]
            for j, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if j == 5:
                    it.setForeground(QColor({"已回傳": "#2e7d32", "處理中": "#ef6c00"}.get(status, "#555")))
                if j == 2 and r["tube_bound"] < (r["tube_total"] or 0):
                    it.setForeground(QColor("#c62828"))
                self.worklist.setItem(i, j, it)

    # ================================================================ 相機
    def on_frame(self, img: QImage):
        self.preview.setPixmap(QPixmap.fromImage(img).scaled(self.preview.size(), Qt.KeepAspectRatio,
                                                             Qt.SmoothTransformation))

    def _show_fps(self):
        self.fps_label.setText(f"預覽 {self.camw.measured_fps:.0f} fps　變焦 {self.camw.cam.zoom:.1f}x")

    def zoom(self, f):
        if self.center.currentIndex() == 1:
            self.canvas.zoom(f)
        else:
            self.camw.request("zoom", f)

    def capture(self):
        if not self.case:
            return self.statusBar().showMessage("請先掃描檢體條碼", 4000)
        self.center.setCurrentIndex(0)
        kind = self.capture_kind
        path = str(self._next_photo_path(kind))
        self._pending[path] = (self.case["pathology_no"], kind)
        self.statusBar().showMessage(f"拍照中…（{self.frames[kind][2]}）")
        self.camw.request("capture", path)

    def capture_kind_request(self, kind: str):
        """追蹤系統 /capture?kind=cassette 用。"""
        if kind in self.frames:
            self.set_capture_kind(kind)
        self.capture()

    def on_captured(self, path, w, h):
        pno, kind = self._pending.pop(path, (Path(path).parent.name, "specimen"))
        self.s.add_image(pno, path, kind)
        self.statusBar().showMessage(f"已儲存 {path}（{w}×{h}，{w * h / 1e6:.1f} MP）", 8000)
        if self.case and self.case["pathology_no"] == pno:
            self.refresh_thumbs()
            self.refresh_worklist()

    def set_capture_kind(self, kind: str):
        self.capture_kind = kind
        (self.btn_kind_spec if kind == "specimen" else self.btn_kind_cass).setChecked(True)
        label = "檢體" if kind == "specimen" else "包埋盒"
        self.btn_capture.setText(f"📷 拍{label} (踏板左)")
        self.btn_capture.setStyleSheet("" if kind == "specimen" else "background:#1565c0;")
        self._update_frame_titles()

    def _update_frame_titles(self):
        counts = getattr(self, "_counts", {})
        for k, (box, _lst, title) in self.frames.items():
            mark = "　● 目前拍攝" if k == self.capture_kind else ""
            box.setTitle(f"{title}（{counts.get(k, 0)}）{mark}")

    def _focus_frame(self, kind):
        other = self.frames["cassette" if kind == "specimen" else "specimen"][1]
        other.clearSelection(); other.setCurrentItem(None)
        self.set_capture_kind(kind)

    def _selected_photo(self):
        for _box, lst, _t in self.frames.values():
            if lst.currentItem() and lst.currentItem().isSelected():
                return lst.currentItem().data(Qt.UserRole)
        return None

    def refresh_thumbs(self):
        pno = self.case["pathology_no"]
        for kind, (box, lst, title) in self.frames.items():
            lst.clear()
            kinds = ("specimen", "drawing") if kind == "specimen" else ("cassette",)
            rows = self.s.images(pno, kinds)
            for im in rows:
                src = im["rendered_path"] if im["rendered_path"] and Path(im["rendered_path"]).exists() \
                    else im["original_path"]
                img = QImage(src)
                label = Path(im["original_path"]).stem.replace(Path(im["original_path"]).parent.name + "_", "")
                it = QListWidgetItem(QIcon(QPixmap.fromImage(img.scaled(280, 224, Qt.KeepAspectRatio))),
                                     label + (" ✎" if im["annotation_path"] else ""))
                it.setData(Qt.UserRole, im["id"])
                it.setToolTip(im["original_path"])
                lst.addItem(it)
            if not rows:
                ph = QListWidgetItem("（尚無照片）\n點選上方『拍攝：" + ("檢體" if kind == "specimen" else "包埋盒") + "』後拍照")
                ph.setFlags(Qt.NoItemFlags)
                lst.addItem(ph)
            self._counts = {**getattr(self, "_counts", {}), kind: len(rows)}
        self._update_frame_titles()

    def delete_photo(self):
        image_id = self._selected_photo()
        if image_id and QMessageBox.question(self, "刪除照片", "從此病例移除所選照片？（原始檔保留在磁碟）") == QMessageBox.Yes:
            self.s.delete_image(image_id)
            self.refresh_thumbs()

    # ================================================================ 繪圖
    def _image_row(self, image_id):
        return next((r for r in self.s.images(self.case["pathology_no"]) if r["id"] == image_id), None)

    def open_annotation(self, image_id):
        row = self._image_row(image_id)
        if not row:
            return
        self.current_image_id = image_id
        self.canvas.set_background(QImage(row["original_path"]))
        if row["annotation_path"] and Path(row["annotation_path"]).exists():
            self.canvas.load_json(Path(row["annotation_path"]).read_text(encoding="utf-8"))
        self.center.setCurrentIndex(1)
        QTimer.singleShot(0, self.canvas.fit)

    def new_from_template(self):
        name = self.organ_combo.currentText()
        img = load_template(name, self.organ_dir)
        folder = self.case_folder()
        path = folder / f"{folder.name}_drawing_{Path(name).stem}_{datetime.now():%H%M%S}.png"
        img.save(str(path))
        image_id = self.s.add_image(self.case["pathology_no"], str(path), "drawing")
        self.refresh_thumbs()
        self.open_annotation(image_id)

    def save_annotation(self):
        if self.current_image_id is None:
            return
        row = self._image_row(self.current_image_id)
        orig = Path(row["original_path"])
        ann = orig.with_name(orig.stem + "_annot.json")
        rendered = orig.with_name(orig.stem + "_annotated.jpg")
        ann.write_text(self.canvas.to_json(), encoding="utf-8")
        self.canvas.render_image().save(str(rendered), "JPG", 92)
        self.s.update_image(self.current_image_id, annotation_path=str(ann), rendered_path=str(rendered))
        self.refresh_thumbs()
        self.statusBar().showMessage(f"標註已儲存：{ann.name}、{rendered.name}（原始影像未變動）", 6000)

    def pick_color(self):
        c = QColorDialog.getColor(self.canvas.color, self)
        if c.isValid():
            self._set_color(c)

    def _set_color(self, c):
        self.canvas.color = c
        self.btn_color.setStyleSheet(f"background:{c.name()};color:white;")

    def on_stamp_used(self, text):
        if self.stamp_to_cass.isChecked() and text[:1].isalpha() and any(ch.isdigit() for ch in text):
            if text not in [c["code"] for c in self.s.cassettes(self.case["pathology_no"])]:
                self.s.add_cassette(self.case["pathology_no"], text, operator=self.cfg.get("operator", ""))
                self.refresh_cassettes()
        if self.auto_inc.isChecked():
            self.stamp_prefix.setCurrentText(next_stamp(text))

    def calibrate(self):
        from .annotation import ShapeItem
        sel = [i for i in self.canvas.scene().selectedItems() if isinstance(i, ShapeItem) and i.kind == "measure"]
        if not sel:
            return QMessageBox.information(self, "量尺校正", "請在拍到量尺的照片上，用「量測」工具畫一條線並選取它。")
        it = sel[0]
        a, b = it.points[0], it.points[-1]
        px = ((b.x() - a.x()) ** 2 + (b.y() - a.y()) ** 2) ** 0.5
        mm, ok = QInputDialog.getDouble(self, "量尺校正", f"此線長 {px:.0f} 像素，實際長度 (mm)：", 10, 0.1, 1000, 1)
        if ok:
            self.cfg["calibration"]["px_per_mm"] = round(px / mm, 3)
            self.cfg.save()
            self.canvas.px_per_mm = px / mm
            it.px_per_mm = px / mm
            it.rebuild()
            QMessageBox.information(self, "量尺校正", f"已更新：{px / mm:.2f} px/mm")

    # ================================================================ 外觀描述 / 範本
    def refresh_template_cats(self):
        self.tpl_cat.blockSignals(True)
        self.tpl_cat.clear(); self.tpl_cat.addItem(""); self.tpl_cat.addItems(self.s.template_categories())
        self.tpl_cat.setItemText(0, "全部分類")
        self.tpl_cat.blockSignals(False)
        self.refresh_templates()

    def refresh_templates(self):
        cat = "" if self.tpl_cat.currentIndex() <= 0 else self.tpl_cat.currentText()
        self.tpl_list.clear()
        kw = self.tpl_kw.text().strip()
        rows = self.s.templates(kw, cat)
        if not rows and kw:          # 關鍵字沒對到 → 逐字拆開再試
            rows = [r for w_ in kw.replace(",", " ").split() for r in self.s.templates(w_, cat)]
        if not rows:                 # 仍無符合 → 顯示該分類全部範本
            rows = self.s.templates("", cat)
        for t in rows:
            it = QListWidgetItem(f"[{t['category']}] {t['title']}")
            it.setData(Qt.UserRole, t["body"])
            it.setToolTip(t["body"])
            self.tpl_list.addItem(it)

    def insert_template(self, it):
        body = it.data(Qt.UserRole).replace("{site}", self.case["site"] or "" if self.case else "")
        self.gross.insertPlainText(body + "\n")

    def manage_templates(self):
        TemplateManager(self.s, self).exec()
        self.refresh_template_cats()

    def start_voice(self):
        self.right_tabs.setCurrentIndex(0)
        self.gross.setFocus()
        self.voice.toggle()

    def save_gross(self):
        if self.case:
            self.s.update_case(self.case["pathology_no"], gross_text=self.gross.toPlainText())
            self.statusBar().showMessage("外觀描述已儲存", 3000)

    # ================================================================ 包埋盒
    def refresh_cassettes(self):
        self.cass.blockSignals(True)
        rows = self.s.cassettes(self.case["pathology_no"])
        self.cass.setRowCount(len(rows))
        for i, c in enumerate(rows):
            vals = [c["code"], str(c["pieces"]), "是" if c["decal"] else "", c["description"]]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setData(Qt.UserRole, c["id"])
                if j in (0, 2):
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c["decal"]:
                    it.setBackground(QColor("#fff3e0"))
                self.cass.setItem(i, j, it)
        self.cass.blockSignals(False)
        n_decal = sum(c["decal"] for c in rows)
        self.cass_summary.setText(f"包埋盒共 {len(rows)} 個（脫鈣 {n_decal}）：" + ", ".join(c["code"] for c in rows))

    def _next_code(self):
        codes = [c["code"] for c in self.s.cassettes(self.case["pathology_no"], include_deleted=True)]
        prefix = self.stamp_prefix.currentText()[:1] if self.stamp_prefix.currentText()[:1].isalpha() else "A"
        n = 1
        while f"{prefix}{n}" in codes:
            n += 1
        return f"{prefix}{n}"

    def add_cassette(self):
        code, ok = QInputDialog.getText(self, "新增包埋盒", "盒號：", text=self._next_code())
        if ok and code.strip():
            self.s.add_cassette(self.case["pathology_no"], code.strip().upper(), operator=self.cfg.get("operator", ""))
            self.refresh_cassettes(); self.refresh_worklist()

    def _selected_cass(self):
        r = self.cass.currentRow()
        if r < 0:
            QMessageBox.information(self, "包埋盒", "請先選取包埋盒")
            return None
        return self.cass.item(r, 0).data(Qt.UserRole), self.cass.item(r, 0).text()

    def delete_cassette(self):
        sel = self._selected_cass()
        if not sel:
            return
        reason, ok = QInputDialog.getText(self, "刪除包埋盒", f"刪除 {sel[1]} 的原因：")
        if ok:
            self.s.update_cassette(sel[0], deleted=1)
            self.s.log_cassette(sel[0], self.case["pathology_no"], sel[1], "刪除", reason, self.cfg.get("operator", ""))
            self.refresh_cassettes(); self.refresh_worklist()

    def cass_event(self, event):
        sel = self._selected_cass()
        if not sel:
            return
        note, ok = QInputDialog.getText(self, event, f"{sel[1]} {event} 備註：")
        if ok:
            if event == "脫鈣":
                self.s.update_cassette(sel[0], decal=1)
            self.s.log_cassette(sel[0], self.case["pathology_no"], sel[1], event, note, self.cfg.get("operator", ""))
            self.refresh_cassettes()

    def on_cass_edit(self, it):
        cid = it.data(Qt.UserRole)
        if it.column() == 1:
            self.s.update_cassette(cid, pieces=int(it.text()) if it.text().isdigit() else 1)
        elif it.column() == 3:
            self.s.update_cassette(cid, description=it.text())

    def show_cass_log(self):
        ev = self.s.cassette_events(self.case["pathology_no"])
        txt = "\n".join(f"{e['at']}  {e['code']:<5} {e['event']:<4} {e['note']}" for e in ev) or "（無紀錄）"
        d = QDialog(self); d.setWindowTitle("包埋盒事件紀錄"); d.resize(600, 400)
        v = QVBoxLayout(d); t = QPlainTextEdit(txt); t.setReadOnly(True); v.addWidget(t)
        bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(d.reject); v.addWidget(bb)
        d.exec()

    def save_residual(self):
        if self.case:
            val = "全包" if self.rb_all.isChecked() else ("有剩餘檢體" if self.rb_res.isChecked() else "")
            self.s.update_case(self.case["pathology_no"], residual=val)

    # ================================================================ 回傳
    def send_case(self):
        c = self.case
        self.save_gross()
        if not (self.rb_all.isChecked() or self.rb_res.isChecked()):
            return QMessageBox.warning(self, "回傳", "請先選擇「檢體全包」或「有剩餘檢體」")
        try:
            path, msg = export_case(self.s, self.lis, self.outbox, self.image_dir, c["pathology_no"])
        except Exception as e:  # noqa: BLE001
            return QMessageBox.critical(self, "回傳失敗", str(e))
        self.refresh_status(); self.refresh_worklist()
        QMessageBox.information(self, "回傳完成", f"{c['pathology_no']} 已回傳\n{msg}\n{path}")

    def status_dict(self):
        if not self.case:
            return {"case": None}
        return {"pathology_no": self.case["pathology_no"], "chart_no": self.case["chart_no"],
                "images": len(self.s.images(self.case["pathology_no"]))}

    @staticmethod
    def _open_folder(p):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

    def closeEvent(self, e):
        self.camw.stop()
        super().closeEvent(e)
