; 數位檢體處理台 Digital Grossing Station — Windows 安裝程式（NSIS 3）
; 建置：makensis -DPAYLOAD=<payload 資料夾> -DOUTFILE=<輸出 exe> GrossingStation.nsi
Unicode true
SetCompressor /SOLID lzma
RequestExecutionLevel admin
ManifestDPIAware true

!define APPNAME   "數位檢體處理台 Digital Grossing Station"
!define APPID     "GrossingStation"
!define VERSION   "1.0.0"
!define PUBLISHER "Digital Grossing Station"
!define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPID}"

Name "${APPNAME}"
OutFile "${OUTFILE}"
InstallDir "C:\GrossingStation"
InstallDirRegKey HKLM "Software\${APPID}" "InstallDir"
BrandingText "${APPNAME} ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Digital Grossing Station"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileDescription" "Digital Grossing Station Setup"
VIAddVersionKey "LegalCopyright" ""
VIAddVersionKey "CompanyName" "${PUBLISHER}"

!include "MUI2.nsh"
!include "x64.nsh"
!define MUI_ICON   "${PAYLOAD}\app\grossing\app.ico"
!define MUI_UNICON "${PAYLOAD}\app\grossing\app.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TEXT "本精靈將安裝 ${APPNAME} ${VERSION}。$\r$\n$\r$\n內含執行環境（Python 3.12、Qt 6、OpenCV），不需另外安裝其他軟體。$\r$\n$\r$\n建議安裝在 C:\GrossingStation，使一般使用者帳號也能寫入照片與資料庫。"
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchApp
!define MUI_FINISHPAGE_RUN_TEXT "立即啟動數位檢體處理台"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "TradChinese"

Function LaunchApp
  SetOutPath "$INSTDIR\app"
  Exec '"$INSTDIR\python\pythonw.exe" "$INSTDIR\app\main.py"'
FunctionEnd

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "本程式需要 64 位元 Windows 10/11。"
    Abort
  ${EndIf}
  SetRegView 64
FunctionEnd

Section "主程式（必要）" SecMain
  SectionIn RO
  SetOutPath "$INSTDIR"
  ; 升級時先移除舊版程式碼與執行環境（data 與 config.json 保留）
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\app\grossing"

  SetOutPath "$INSTDIR\python"
  File /r "${PAYLOAD}\python\*.*"

  SetOutPath "$INSTDIR\app"
  File /r /x "config.json" "${PAYLOAD}\app\*.*"
  ; config.json：已存在就不覆蓋，保留院方設定
  SetOverwrite off
  File "${PAYLOAD}\app\config.json"
  SetOverwrite on
  CreateDirectory "$INSTDIR\app\data"

  ; 允許一般使用者寫入資料夾（照片、資料庫、設定）
  nsExec::ExecToLog 'icacls "$INSTDIR\app" /grant *S-1-5-32-545:(OI)(CI)M /T /Q'

  ; 開始功能表
  CreateDirectory "$SMPROGRAMS\數位檢體處理台"
  CreateShortcut "$SMPROGRAMS\數位檢體處理台\數位檢體處理台.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\app\main.py"' "$INSTDIR\app\grossing\app.ico" 0 SW_SHOWMAXIMIZED "" "Digital Grossing Station"
  CreateShortcut "$SMPROGRAMS\數位檢體處理台\設定檔 config.json.lnk" "notepad.exe" '"$INSTDIR\app\config.json"'
  CreateShortcut "$SMPROGRAMS\數位檢體處理台\照片資料夾.lnk" "$INSTDIR\app\data"
  CreateShortcut "$SMPROGRAMS\數位檢體處理台\解除安裝.lnk" "$INSTDIR\Uninstall.exe"

  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKLM "Software\${APPID}" "InstallDir" "$INSTDIR"
  WriteRegStr HKLM "${UNINSTKEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKLM "${UNINSTKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${UNINSTKEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKLM "${UNINSTKEY}" "DisplayIcon" "$INSTDIR\app\grossing\app.ico"
  WriteRegStr HKLM "${UNINSTKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${UNINSTKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKLM "${UNINSTKEY}" "NoModify" 1
  WriteRegDWORD HKLM "${UNINSTKEY}" "NoRepair" 1
SectionEnd

Section "桌面捷徑" SecDesktop
  CreateShortcut "$DESKTOP\數位檢體處理台.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\app\main.py"' "$INSTDIR\app\grossing\app.ico" 0 SW_SHOWMAXIMIZED
SectionEnd

Section /o "開機自動啟動（取材台專用電腦）" SecAutostart
  CreateShortcut "$SMSTARTUP\數位檢體處理台.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\app\main.py"' "$INSTDIR\app\grossing\app.ico" 0 SW_SHOWMAXIMIZED
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMain} "程式本體與內建執行環境。"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} "在桌面建立啟動捷徑。"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecAutostart} "Windows 登入後自動開啟本程式。"
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  SetRegView 64
  Delete "$DESKTOP\數位檢體處理台.lnk"
  Delete "$SMSTARTUP\數位檢體處理台.lnk"
  RMDir /r "$SMPROGRAMS\數位檢體處理台"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\app\grossing"
  RMDir /r "$INSTDIR\app\docs"
  Delete "$INSTDIR\app\main.py"
  Delete "$INSTDIR\app\README.md"
  Delete "$INSTDIR\app\requirements.txt"
  Delete "$INSTDIR\Uninstall.exe"
  MessageBox MB_YESNO|MB_ICONQUESTION "是否一併刪除照片、資料庫與設定檔？$\r$\n（$INSTDIR\app\data 與 config.json）$\r$\n$\r$\n選「否」可保留資料供日後重新安裝使用。" /SD IDNO IDNO keep
    RMDir /r "$INSTDIR\app"
  keep:
  RMDir "$INSTDIR\app"
  RMDir "$INSTDIR"
  DeleteRegKey HKLM "${UNINSTKEY}"
  DeleteRegKey HKLM "Software\${APPID}"
SectionEnd
