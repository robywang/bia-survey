const fs = require("fs");
const D = require("docx");
const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, AlignmentType,
  HeadingLevel, LevelFormat, ImageRun, PageBreak, Footer, PageNumber, BorderStyle, TableOfContents } = D;

const ROOT = "/home/user/GrossingStation";
const FONT = { ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft JhengHei", cs: "Arial" };
const W = 9638; // A4, 2cm margins

// "**bold**" inline markup → runs
function runs(text, opts = {}) {
  return text.split(/(\*\*[^*]+\*\*)/).filter(Boolean).map(t =>
    t.startsWith("**") ? new TextRun({ text: t.slice(2, -2), bold: true, font: FONT, ...opts })
                       : new TextRun({ text: t, font: FONT, ...opts }));
}
const P = (text, o = {}) => new Paragraph({ children: runs(text, o.run), spacing: { after: 120, line: 300 }, ...o.p });
const H1 = t => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun({ text: t, font: FONT })] });
const H2 = t => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun({ text: t, font: FONT })] });
const B = (t, lvl = 0) => new Paragraph({ numbering: { reference: "bul", level: lvl }, children: runs(t), spacing: { after: 60, line: 288 } });
const N = (t, ref = "num") => new Paragraph({ numbering: { reference: ref, level: 0 }, children: runs(t), spacing: { after: 60, line: 288 } });
const NOTE = t => new Paragraph({ children: runs(t, { size: 20 }), spacing: { before: 60, after: 160 },
  shading: { type: ShadingType.CLEAR, fill: "FFF4E5" }, border: { left: { style: BorderStyle.SINGLE, size: 18, color: "EF6C00", space: 6 } } });

function table(widthsPct, rows, { header = true, fontSize = 18 } = {}) {
  const tot = widthsPct.reduce((a, b) => a + b, 0);
  const cw = widthsPct.map(x => Math.floor(W * x / tot));
  cw[cw.length - 1] += W - cw.reduce((a, b) => a + b, 0);
  return new Table({
    width: { size: W, type: WidthType.DXA }, columnWidths: cw,
    rows: rows.map((r, i) => new TableRow({
      tableHeader: header && i === 0,
      children: r.map((c, j) => new TableCell({
        width: { size: cw[j], type: WidthType.DXA },
        margins: { top: 60, bottom: 60, left: 90, right: 90 },
        shading: header && i === 0 ? { type: ShadingType.CLEAR, fill: "0D2C54" } : (i % 2 === 0 ? { type: ShadingType.CLEAR, fill: "F3F6FA" } : undefined),
        children: String(c).split("\n").map(line => new Paragraph({ spacing: { after: 20 },
          children: runs(line, { size: fontSize, ...(header && i === 0 ? { bold: true, color: "FFFFFF" } : {}) }) })),
      })),
    })),
  });
}
const img = (file, wPx, hPx) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 60 },
  children: [new ImageRun({ type: "png", data: fs.readFileSync(file), transformation: { width: wPx, height: hPx } })] });
const caption = t => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200 }, children: runs(t, { size: 18, color: "666666", italics: true }) });

const today = "2026年12月11日";
const children = [
  // ---------------- 封面
  new Paragraph({ spacing: { before: 2400, after: 200 }, alignment: AlignmentType.CENTER,
    children: [new TextRun({ text: "數位檢體處理台", font: FONT, size: 64, bold: true, color: "0D2C54" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200 },
    children: [new TextRun({ text: "Digital Grossing Station", font: FONT, size: 36, color: "1565C0" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 1200 },
    children: [new TextRun({ text: "設備建議與系統說明書", font: FONT, size: 40, bold: true })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, children: runs("對應：數位檢體處理台共5組招標案 財物採購規格說明書", { size: 22, color: "555555" }) }),
  new Paragraph({ alignment: AlignmentType.CENTER, children: runs(`軟體版本 1.0.0　｜　${today}`, { size: 22, color: "555555" }) }),
  new Paragraph({ children: [new PageBreak()] }),

  new Paragraph({ children: runs("目錄", { size: 32, bold: true }), spacing: { after: 200 } }),
  new TableOfContents("目錄", { hyperlink: true, headingStyleRange: "1-2" }),
  new Paragraph({ children: [new PageBreak()] }),

  // ---------------- 1
  H1("1. 系統概述"),
  P("本系統把病理組織取材流程數位化，安裝在 Grossing Hood 內。系統包含高解析工業相機、腳踏板、指向性麥克風、條碼掃描器與 21.5 吋防水觸控電腦。操作人員不必用手操作電腦，就能完成以下工作："),
  B("掃描病理處理單條碼，自動帶入病患資料並綁定病理號；系統同時以病理號建立相片資料夾。"),
  B("用腳踏板拍攝**檢體照片**與**包埋盒照片**，自動存入該病理號的資料夾。"),
  B("在照片或器官範本上標註切面位置、蓋包埋盒戳章、量測長度。"),
  B("用語音或範本撰寫外觀描述，並管理包埋盒、脫鈣與剩餘檢體紀錄。"),
  B("一鍵把描述、繪圖、照片與包埋盒明細回傳病理報告系統。"),

  // ---------------- 2
  H1("2. 設備建議"),
  P("以下型號為 2026 年 12 月查得的公開資料。**下單前請向代理商取得最新規格表與報價，並確認台灣代理與保固。**"),
  H2("2.1 單組配置總覽"),
  table([16, 34, 34, 16], [
    ["項目", "建議型號（首選）", "替代方案", "對應規格"],
    ["工業相機", "**Allied Vision exo540CU3**\nSony IMX540，24.5MP，15fps，USB3", "Basler ace 2 **a2A5328-15ucPRO**（24.4MP/15fps）\nIDS **U3-31R0SE**（16.3fps）\nBasler **a2A5060-15ucBAS**（25MP/15fps）", "2.2.ii.1、3、6"],
    ["變焦／對焦鏡頭", "**Computar LensConnect VL6Z1626UC-MPYIR**\n16–96mm、1.1\"、USB 電動變焦＋對焦", "Optotune **ELM-25-3.2-18-C-E** 液態鏡頭（搭 Basler）\nOptotune **EL-16-40-TC-VIS-5D-C** + Lens Driver 4", "2.2.ii.2、驗收 AF"],
    ["懸臂架／光源", "可調式懸臂＋環形 LED（演色性 CRI≥95）\n背光板選配", "依病理部現場討論", "2.2.ii.4、5"],
    ["觸控電腦", "21.5\" 無風扇、前面板 IP65 Panel PC\n（由院方洽詢工業電腦廠商，依 2.4 檢核表選型）", "參考：Assured Systems ARC-21W33、Advantech PPC-321SW、ipc2u WMP-22P-IP0A-i5UE", "2.2.iii"],
    ["三踏板", "**Kinesis Savant Elite2 FPW30A-IPX8**\n三踏板、IPX8、可程式、UL 60601-1", "Suns FS-8 USB（IP68）", "2.2.i.1"],
    ["指向性麥克風", "鵝頸式指向麥克風\n例：Shure MX412 + Shure X2u（XLR→USB）", "頭戴式降噪麥克風\n例：Philips SpeechOne", "2.2.i.2"],
    ["條碼掃描器", "2D 有線掃描器（USB 鍵盤模式，支援 1D/QR/DataMatrix）", "—", "2.2.2.i.1"],
  ]),
  H2("2.2 相機解析度注意事項"),
  P("規格要求「**2,500 萬畫素 (25MP) 或以上**」。Sony IMX540 實際為 24.4–24.5MP（5328×4608），若評審從嚴解讀，**可能被判定不符**。若有疑慮，建議改選 **Basler a2A5060-15ucBAS**，官方標示為 25MP、15fps、USB3。"),
  H2("2.3 自動對焦：具體產品"),
  P("驗收會測試「不同高度檢體下的自動對焦準確性與速度」。工業相機本身沒有自動對焦，必須搭配電動對焦鏡頭或液態鏡頭。以下三個方案都是現貨產品，都支援 1.1\" 感光元件與 C-mount："),
  table([12, 24, 13, 13, 38], [
    ["方案", "鏡頭型號", "變焦", "對焦", "優缺點"],
    ["**A. 建議投標用**", "**Computar LensConnect VL6Z1626UC-MPYIR**\n16–96mm、F2.6–F16、1.1\"、單條 USB", "電動光學 6 倍", "步進馬達", "優點：變焦、對焦、光圈都能由踏板和軟體控制，最符合規格書文字。\n缺點：鏡頭標示為 12MP 等級，在 25MP 相機上放大看細部時銳利度會打折；對焦約 0.5–1.5 秒。"],
    ["**B. 畫質最好**", "**Optotune ELM-25-3.2-18-C-E**\n25mm、1.1\"，搭配 **Basler a2A5060-15ucBAS**", "僅數位變焦", "液態鏡頭，毫秒級", "優點：對焦最快、沒有機械磨損，由相機直接控制。\n缺點：沒有光學變焦鏡頭，須先與院方確認是否符合「需具備變焦鏡頭功能」。"],
    ["**C. 保留光學變焦**", "**Optotune EL-16-40-TC-VIS-5D-C**（裝在相機與鏡頭之間）＋ **Lens Driver 4**（USB）＋ 1.1\" 高解析手動變焦鏡", "手動光學變焦", "液態鏡頭，約 20ms", "優點：保有高解析的光學變焦，對焦又快。\n缺點：組件較多，變焦需用手轉。"],
  ], { fontSize: 17 }),
  P("其他可替代的液態鏡頭：**Corning Varioptic C-C-39N0-250**（25mm、1.1\"、20MP 等級，USB-M 控制器），評估套件定價 US$1,995。"),
  P("**建議做法：**"),
  N("投標主案採用**方案 A**，它是唯一電動變焦與電動對焦都具備、能由踏板直接控制的產品。", "num1"),
  N("同時向代理商借**方案 B** 的樣品，在現場用真實檢體比較畫質；若院方接受 25MP 數位變焦，可改用方案 B。", "num1"),
  N("光圈收到 F5.6–F8 並調高照明，可以加大合焦範圍，對應驗收要求「合焦範圍不得過小」。", "num1"),
  N("軟體已內建對比式自動對焦；選定鏡頭後，把廠商開發套件的「設定對焦位置」與「設定變焦位置」接進程式即可。", "num1"),

  H2("2.4 電腦規格逐項檢核表"),
  P("提供給工業電腦廠商報價時逐項填寫："),
  table([8, 62, 15, 15], [
    ["條目", "要求", "廠商回覆", "檢核"],
    ["1", "無風扇設計，可壁掛／嵌入", "", "☐"],
    ["2", "內建喇叭 2W × 2", "", "☐"],
    ["3", "21.5\"、16:9、1920×1080 以上、對比 ≥ 1200:1", "", "☐"],
    ["4", "Intel Core i5 第 12 代 10 核心（如 i5-1245U/UE）以上", "", "☐"],
    ["5", "電容式觸控", "", "☐"],
    ["6", "DDR5 SO-DIMM ≥ 32GB", "", "☐"],
    ["7", "M.2 SSD ≥ 512GB", "", "☐"],
    ["8", "2.5GbE 網路埠 × 2 以上", "", "☐"],
    ["9", "USB 3.2 × 3、USB 2.0 × 1、Type-C × 1 以上", "", "☐"],
    ["10", "原生 RS-232/422/485 × 1（不可用 USB 轉接）", "", "☐"],
    ["11–12", "Wi-Fi 6E、Bluetooth 5.3 以上", "", "☐"],
    ["13", "Audio jack（ALC888S）", "", "☐"],
    ["14", "前面板 IP65", "", "☐"],
    ["15", "電源開關、AT/ATX 切換、FCC/CE 認證", "", "☐"],
    ["16", "外形 ≤ 538 × 342 × 70 mm", "", "☐"],
    ["17", "操作溫度 0–40 °C；存放溫度 −20–60 °C", "", "☐"],
    ["18", "Windows 11 Pro 中文 64 位元", "", "☐"],
  ]),
  H2("2.5 USB 頻寬配置"),
  P("25MP、15fps 的原始影像約 370 MB/s，接近 USB 3.0 的實際上限，因此："),
  B("相機**單獨接**一個原生 USB 3.2 埠，不要經過 USB Hub。"),
  B("腳踏板、條碼機、麥克風、鏡頭控制接其他 USB 埠。"),
  B("使用相機原廠的 USB3 線材（3 公尺以內）；懸臂佈線較長時改用主動式光纖 USB3 線。"),
  H2("2.6 交付批次"),
  table([15, 15, 70], [
    ["批次", "年度", "交付項目"],
    ["1", "115", "整合式螢幕主機 2 台、相機 2 台、操作手冊 1 份、資訊整合與軟體介接服務"],
    ["2", "116", "整合式螢幕主機 1 台、相機 1 台"],
    ["3", "117", "整合式螢幕主機 1 台、相機 1 台"],
    ["4", "118", "整合式螢幕主機 1 台、相機 1 台"],
  ]),
  P("每批於通知次日起 90 個日曆天內完成交貨、安裝、上線與教育訓練；保固自驗收合格日起 2 年。"),

  // ---------------- 3
  new Paragraph({ children: [new PageBreak()] }),
  H1("3. 軟體功能與規格對照"),
  img(`${ROOT}/docs/screenshot_camera_cassette.png`, 600, 360),
  caption("圖 1　拍照畫面：紅框為檢體照片、藍框為病理號包埋盒照片"),
  img(`${ROOT}/docs/screenshot_annotation.png`, 600, 350),
  caption("圖 2　繪圖標註（Gross Drawing）：箭頭、方框、圓形、戳章 A1/A2、量測 mm"),
  table([32, 68], [
    ["規格書要求", "軟體實作"],
    ["三踏板：拍照、放大、縮小", "踏板預設對應 F13／F14／F15（用踏板廠商工具設定）；鍵盤替代鍵為 F5／F6／F7"],
    ["語音輸入", "F8 或「語音輸入」按鈕，使用 Windows 11 內建語音輸入，中英文可混說；需要離線時可改用 Vosk"],
    ["即時預覽 ≥ 15fps", "相機在獨立執行緒運作，畫面上顯示實測 fps（測試達 15 fps）"],
    ["變焦、自動對焦", "有電動鏡頭時用光學變焦，否則用數位變焦；拍照前自動執行對比式自動對焦"],
    ["條碼自動綁定病患資訊", "掃描後查詢 LIS，帶入病歷號、姓名、性別、年齡並綁定病理號與管號"],
    ["**掃描病理處理單條碼後建立病理號資料夾**", "掃描後立即在拍照相片資料夾下建立 <病理號> 子資料夾，該病理號的照片都自動存入；資料夾位置可在「設定」中更改"],
    ["**檢體照片、包埋盒照片位置框**", "拍照畫面下方分紅、藍兩框；用按鈕或 F9 切換，踏板拍的照片會存到目前選擇的框"],
    ["近三天病理紀錄", "左側「近 3 天病理」分頁（天數可調整）"],
    ["工作清單狀態", "顯示管數／已綁定數、已簽收、審核狀態、照片數、包埋盒數、回傳狀態"],
    ["向量繪圖、自訂筆觸", "直線、箭頭、圓形、方框、自由筆，可選顏色與線寬"],
    ["戳章、文字註解", "戳章字可自訂（A1、B1、1…），自動遞增並可拖曳；蓋章時自動建立同名包埋盒"],
    ["器官範本", "內建 Breast、Lung、Stomach、Colon、Uterus、Kidney、Thyroid；可另外加入院方自己的圖檔"],
    ["圖層管理", "原始照片永不修改；標註另存向量檔（*_annot.json），報告用合成圖另存 *_annotated.jpg"],
    ["編輯功能", "復原、重做、橡皮擦、刪除物件、清除全部"],
    ["影像測量", "「量測」工具直接顯示 mm 數值；可拍量尺照片做校正"],
    ["包埋盒回傳", "回傳時產生 cassettes.csv 與 gross_report.json"],
    ["追蹤系統驅動拍照", "本機介面：/open?pathology_no=…&chart_no=…、/capture?kind=specimen 或 cassette；也可用命令列帶入病理號"],
    ["外觀報告範本", "可分類、設定關鍵字；依關鍵字建議範本，雙擊帶入，並自動代入部位"],
    ["剩餘檢體、包埋盒明細與紀錄", "記錄全包或有剩餘、包埋盒明細、脫鈣註記、刪除紀錄、重脫鈣／重脫水紀錄，回傳時一併送出"],
    ["LIS 與追蹤系統銜接", "介接程式已預留；需依院方資訊室提供的介面規格完成"],
  ]),

  // ---------------- 4
  new Paragraph({ children: [new PageBreak()] }),
  H1("4. 軟體安裝"),
  H2("4.1 系統需求"),
  B("Windows 10／11 64 位元（建議 Windows 11 Pro）。"),
  B("約 600 MB 磁碟空間（不含照片）；照片每張約 5–10 MB，請預留足夠空間或改存 NAS。"),
  B("安裝程式內含所有執行環境（Python 3.12、Qt 6、OpenCV），不需另外安裝其他軟體。"),
  H2("4.2 安裝步驟"),
  N("以系統管理員身分執行 **GrossingStation-Setup-1.0.0.exe**。", "num2"),
  N("安裝位置建議使用預設的 **C:\\GrossingStation**，讓一般使用者帳號也能寫入照片與資料庫。", "num2"),
  N("選擇要建立的捷徑：桌面捷徑（預設勾選）、開機自動啟動（取材台專用電腦建議勾選）。", "num2"),
  N("安裝完成後可直接啟動；之後從桌面或開始功能表的「數位檢體處理台」開啟。", "num2"),
  NOTE("**升級：**直接執行新版安裝程式即可。照片、資料庫與設定檔（config.json）會保留，不會被覆蓋。"),
  NOTE("**解除安裝：**從 Windows「設定 → 應用程式」移除。解除安裝時會詢問是否一併刪除照片與資料，選「否」可保留。"),
  H2("4.3 第一次設定（config.json）"),
  P("從開始功能表「數位檢體處理台 → 設定檔 config.json」開啟，修改後重新啟動程式即生效："),
  table([30, 70], [
    ["設定項目", "說明"],
    ["camera.backend", "simulated：無相機展示模式；opencv：一般 USB 相機；pylon：Basler 相機（需安裝 Basler pylon）"],
    ["image_export_dir", "拍照相片資料夾，例如 \\\\NAS\\Pathology\\Gross；也可在程式「設定 → 選擇拍照相片資料夾」中更改"],
    ["photo_name_pattern", "照片檔名規則，預設 {pathology_no}_{kind}_{seq:02d}.jpg，可加入 {chart_no}、{datetime}"],
    ["pedal", "三個踏板對應的按鍵，預設 F13／F14／F15"],
    ["lis.backend", "mock：展示用假資料；rest：連接院方 LIS（需填 base_url）"],
    ["calibration.px_per_mm", "量測比例；可用程式內「量尺校正」自動更新"],
    ["voice.backend", "windows：Windows 語音輸入；vosk：離線辨識；none：關閉"],
  ]),
  H2("4.4 周邊設定"),
  B("**腳踏板：**用 Kinesis SmartSet 程式把左、中、右踏板分別設定為 F13、F14、F15。"),
  B("**條碼掃描器：**設定為 USB 鍵盤模式，結尾送出 Enter。"),
  B("**麥克風：**在 Windows「設定 → 系統 → 音效」把指向性麥克風設為預設輸入裝置。"),
  B("**相機：**先安裝相機原廠驅動（Allied Vision Vimba X、Basler pylon 或 IDS peak），再修改 camera.backend。"),

  // ---------------- 5
  H1("5. 操作流程"),
  N("**掃描病理處理單條碼**：上方顯示病患資料，系統自動建立病理號資料夾。", "num3"),
  N("**拍攝檢體照片**：確認選擇「拍攝：檢體」，用中、右踏板調整放大縮小，踩左踏板拍照，照片出現在紅框。", "num3"),
  N("**拍攝包埋盒照片**：按「拍攝：包埋盒」或 F9 切換，踩左踏板拍照，照片出現在藍框。", "num3"),
  N("**繪圖標註**：雙擊照片進入繪圖，標示切面並蓋 A1、A2… 戳章（自動建立包埋盒），完成後按「儲存標註」。", "num3"),
  N("**外觀描述**：按 F8 語音輸入，或用關鍵字找範本後雙擊帶入，再補上尺寸。", "num3"),
  N("**包埋盒**：確認塊數與描述，需要時標記脫鈣；選擇「檢體全包」或「有剩餘檢體」。", "num3"),
  N("**回傳**：按「完成並回傳病理報告系統」。", "num3"),
  H2("5.1 簡易故障排除"),
  table([35, 65], [
    ["狀況", "處理方式"],
    ["畫面顯示 SIMULATED CAMERA", "config.json 的 camera.backend 仍是 simulated，或相機未連線；檢查 USB 線並確認驅動已安裝"],
    ["預覽卡頓、低於 15fps", "確認相機單獨接在 USB 3.2 埠，沒有經過 Hub"],
    ["踩踏板沒有反應", "確認踏板按鍵設定為 F13–F15，且程式視窗在前景"],
    ["掃條碼沒有帶出資料", "檢查 LIS 連線設定（lis.base_url）與網路；條碼機需送出 Enter"],
    ["程式異常關閉", "錯誤紀錄位於 C:\\GrossingStation\\app\\data\\logs\\error.log，請提供給維護廠商"],
  ]),
  H2("5.2 清潔維護注意事項"),
  B("觸控螢幕前面板為 IP65，可用 75% 酒精擦拭；請勿直接噴灑液體，也不要用含氯漂白劑。"),
  B("腳踏板為 IPX8，可用消毒濕巾擦拭；USB 接頭端不防水，請保持乾燥。"),
  B("相機鏡頭請用鏡頭紙或拭鏡布清潔，避免福馬林蒸氣長期附著；建議加裝保護濾鏡。"),
  B("每月確認一次量尺校正，並備份 C:\\GrossingStation\\app\\data 資料夾。"),

  // ---------------- 6
  H1("6. 正式上線前待辦事項"),
  table([30, 70], [
    ["項目", "內容"],
    ["LIS／追蹤系統介接", "取得院方資訊室的 API、HL7 或資料庫規格，完成病患查詢、近期紀錄、資料回傳"],
    ["鏡頭控制", "依最後選定的鏡頭方案，接上廠商開發套件的對焦與變焦控制"],
    ["相機驅動", "Allied Vision 與 IDS 相機需各新增一組連線程式（Basler 已支援）"],
    ["使用者登入與權限", "醫師、醫檢師帳號，以及操作者稽核紀錄"],
    ["資料保存", "決定照片存放位置（NAS 或 PACS）與保存年限"],
    ["實機驗收", "在 Windows 11 觸控電腦上完成安裝、相機、踏板、語音、條碼的整合測試"],
  ]),

  H1("7. 參考來源"),
  ...[
    "Allied Vision exo540CU3：alliedvision.com/en/products/area-scan-cameras/exo/exo-usb3-0/view/1992",
    "Basler a2A5328-15umPRO：baslerweb.com/en/products/cameras/area-scan-cameras/ace2/a2A5328-15umPRO/",
    "Basler a2A5060-15ucBAS：baslerweb.com/en-in/shop/a2a5060-15ucbas/",
    "IDS U3-31R0SE：en.ids-imaging.com/store/u3-31r0se-rev-1-2.html",
    "Computar VL6Z1626UC-MPYIR：edmundoptics.com/p/16---96mm-lensconnect-bh-series-variable-focal-length-lens/49939/",
    "Optotune ELM-25-3.2-18-C-E：baslerweb.com/en/shop/optotune-lens-elm-25-3-2-18-c-e",
    "Optotune EL-16-40-TC 規格表：1stvision.com/lens/Optotune/dataman/Optotune EL-16-40-TC.pdf",
    "Corning Varioptic C-C 系列：edmundoptics.com/p/25mm-fl-corningr-variopticr-c-c-series-c-mount-liquid-lens-evaluation-kit/57492/",
    "Assured Systems ARC-21W33：assured-systems.com/wp-content/uploads/ARC-21W33.pdf",
    "Advantech PPC-321SW：advantech.com（PPC-321SW RPL 產品頁）",
    "ipc2u WMP-22P-IP0A-i5UE：ipc2u.com/catalog/wmp-22p-ip0a-i5ue/",
    "Kinesis Savant Elite2 IPX8：kinesis-ergo.com/?p=966",
  ].map(t => B(t)),
];

const doc = new Document({
  creator: "Digital Grossing Station", title: "數位檢體處理台 設備建議與系統說明書",
  styles: {
    default: { document: { run: { font: FONT, size: 22 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 32, bold: true, color: "0D2C54" },
        paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, outlineLevel: 0,
          border: { bottom: { style: BorderStyle.SINGLE, size: 8, color: "1565C0", space: 4 } } } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: "1565C0" },
        paragraph: { spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: [
    { reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 480, hanging: 280 } } } }] },
    ...["num", "num1", "num2", "num3"].map(r => ({ reference: r, levels: [{ level: 0, format: LevelFormat.DECIMAL,
      text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 480, hanging: 320 } } } }] })),
  ] },
  features: { updateFields: true },
  sections: [{
    properties: { page: { margin: { top: 1134, bottom: 1134, left: 1134, right: 1134 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [new TextRun({ text: "數位檢體處理台 設備建議與系統說明書　—　第 ", font: FONT, size: 18, color: "888888" }),
        new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 18, color: "888888" }),
        new TextRun({ text: " 頁", font: FONT, size: 18, color: "888888" })] })] }) },
    children,
  }],
});
Packer.toBuffer(doc).then(b => { fs.writeFileSync(process.argv[2], b); console.log("written"); });
