# 數位檢體處理台 Digital Grossing Station

給病理部 Grossing Hood 用的取材工作站軟體。流程是：掃描條碼綁定檢體 → 用腳踏板拍照 → 繪圖標註 → 用語音或範本寫外觀描述 → 處理包埋盒 → 回傳病理報告系統。
使用 Python 3.10+、PySide6 與 OpenCV 撰寫，目標平台為 Windows 11 Pro。

## 安裝與執行
```
pip install -r requirements.txt
python main.py
```
- 沒有接相機時，`config.json` 的 `camera.backend` 用 `simulated`，可以完整走一遍操作流程。
- 接 USB/UVC 相機時改為 `opencv`；接 Basler 相機時改為 `pylon`，並安裝 pylon 與 `pip install pypylon`。
- 正式部署時可以用 PyInstaller 打包成單一程式：`pyinstaller --noconsole --name GrossingStation main.py`

## 規格書對照

| 規格條目 | 實作位置 |
|---|---|
| 三踏板：拍照、放大、縮小 | `config.json → pedal`，預設 F13/F14/F15（踏板以廠商工具設定成這三個鍵）；鍵盤替代鍵為 F5/F6/F7 |
| 語音輸入 | F8 或「語音輸入」按鈕：使用 Windows 11 語音輸入（Win+H，中英混合）；需離線時可改用 Vosk |
| 即時預覽 ≥15fps | 相機在獨立執行緒中運作，畫面右下顯示實測 fps |
| 變焦、自動對焦 | 有電動鏡頭時用光學變焦，沒有則用數位變焦（裁切原生像素）；自動對焦採對比式，拍照前自動執行 |
| 條碼自動綁定、病患資訊 | 頂部條碼框，掃描後查詢 LIS 並綁定病理號與管號 |
| 掃病理處理單條碼即建立病理號資料夾 | 掃描後立即在「拍照相片資料夾」下建立 `<病理號>/`，該病理號的照片都自動存進去；資料夾可在「設定 → 選擇拍照相片資料夾」更改 |
| 檢體照片、包埋盒照片兩個位置框 | 拍照分頁下方的紅框是檢體照片，藍框是包埋盒照片；用「拍攝：檢體／包埋盒」按鈕或 F9 切換，踏板拍照會存到目前選擇的框 |
| 近三天病理紀錄 | 左側「近 3 天病理」分頁（天數可在 config 調整） |
| 工作清單狀態 | 顯示管數/已綁定數、已簽收、審核狀態、照片數、包埋盒數、回傳狀態 |
| 向量繪圖：直線/箭頭/圓/方框、自由筆、顏色與線寬 | 「② 繪圖標註」 |
| 戳章 A1/B1/1…、可拖曳、文字註解 | 戳章字可自訂並自動遞增，蓋章時會自動建立同名包埋盒 |
| 器官範本 | 內建 Breast/Lung/Stomach/Colon/Uterus/Kidney/Thyroid；自訂圖檔放到 `data/organ_templates/` 即可加入 |
| 圖層獨立儲存 | 原始 JPG 不會被修改；標註另存 `*_annot.json`（向量），報告用影像另存 `*_annotated.jpg` |
| 復原、橡皮擦、刪除物件 | 支援復原/重做、橡皮擦、Delete 鍵刪除、清除全部 |
| 影像量測 | 「量測」工具顯示 mm 值；在「設定 → 量尺校正」中拍量尺照片校正 px/mm |
| 包埋盒回寫 | 回傳時產出 `cassettes.csv` 與 `gross_report.json` |
| 追蹤系統驅動拍照、傳入病理號與病歷號 | 本機 API：`http://127.0.0.1:8765/open?pathology_no=..&chart_no=..`、`/capture?kind=specimen` 或 `/capture?kind=cassette`；或以命令列 `--pathology --chart` 啟動 |
| 檔名含病理號，存到指定路徑 | `<拍照相片資料夾>/<病理號>/<病理號>_specimen_01.jpg`、`<病理號>_cassette_01.jpg`；命名規則可在 `config.json → photo_name_pattern` 修改（可加入 `{chart_no}`、`{datetime}`） |
| 外觀報告範本：分類、關鍵字 | 「設定 → 外觀報告範本設定」；右側可依關鍵字查找，雙擊帶入，`{site}` 會自動代入部位 |
| 全包或有剩餘、包埋盒明細、脫鈣、刪除紀錄、重脫鈣/重脫水紀錄 | 「包埋盒」分頁，所有事件都記錄在 `cassette_events`，回傳時一併送出 |
| LIS 與病理追蹤系統銜接 | `grossing/core/lis.py`：`MockLIS` 用於展示；`RestLIS` 為介接範本，需依院方 API 調整 |

## 正式上線前還要完成的工作
1. **LIS 與追蹤系統介接**：需取得院方資訊室的 API、HL7 或 DB 規格，再實作 `RestLIS.lookup / history / push_case`。
2. **電動鏡頭驅動**：依所選鏡頭的 SDK 實作 `_set_focus` 與光學變焦（見 `camera.py` 的 `LensConnectMixin`）。
3. **其他廠牌相機**：Allied Vision（Vimba X）與 IDS（peak）各需新增一個 `CameraBase` 子類別。
4. **使用者登入與權限**：醫師、醫檢師帳號，以及稽核欄位 `operator`。
5. **資料備份**：決定影像存放位置（NAS 或 PACS）與保存年限。

## Windows 安裝程式
- 成品：`dist/GrossingStation-Setup-1.0.0.exe`（約 68 MB，內含 Python 3.12、Qt 6、OpenCV，不需另外安裝其他軟體）
- 預設安裝到 `C:\GrossingStation`，會建立桌面與開始功能表捷徑，並可選擇開機自動啟動；升級時保留 `data/` 與 `config.json`
- 無人值守安裝：`GrossingStation-Setup-1.0.0.exe /S /D=C:\GrossingStation`
- 重新建置（Linux／WSL，需要 nsis、curl、pip）：`bash installer/build_installer.sh`
- 錯誤紀錄：`C:\GrossingStation\app\data\logs\error.log`
