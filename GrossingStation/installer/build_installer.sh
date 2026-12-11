#!/usr/bin/env bash
# 在 Linux（需 makensis、curl、pip）或 WSL 上建置 Windows 安裝程式。
# 用法：bash installer/build_installer.sh  → 產生 dist/GrossingStation-Setup-<版本>.exe
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
VER=$(grep -oP '__version__ = "\K[^"]+' "$HERE/main.py")
PYVER=3.12.8
WORK="${WORK:-$HERE/build}"; OUT="$HERE/dist"
rm -rf "$WORK/payload"; mkdir -p "$WORK/wheels" "$WORK/payload/python" "$WORK/payload/app" "$OUT"
cd "$WORK"
[ -f python.nupkg ] || curl -sSL -o python.nupkg "https://api.nuget.org/v3-flatcontainer/python/$PYVER/python.$PYVER.nupkg"
pip download -q --only-binary=:all: --platform win_amd64 --python-version 3.12 --implementation cp --no-deps -d wheels \
  "PySide6_Essentials==6.8.1" "shiboken6==6.8.1" "opencv-python-headless==4.10.0.84" "numpy==2.1.3"
python3 -I -c "import zipfile,sys;zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" python.nupkg nupkg
P="$WORK/payload/python"; SP="$P/Lib/site-packages"
cp -r nupkg/tools/{DLLs,Lib,python.exe,python3.dll,python312.dll,pythonw.exe,vcruntime140.dll,vcruntime140_1.dll,LICENSE.txt} "$P/"
rm -rf "$P/Lib/"{test,idlelib,tkinter,turtledemo} "$SP"/pip*
for w in wheels/*.whl; do python3 -I -c "import zipfile,sys;zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$w" "$SP"; done
# 精簡 Qt：只留 Core/Gui/Widgets/Svg/Network/OpenGL
cd "$SP/PySide6"
for f in Qt6*.dll; do case ${f%.dll} in Qt6Core|Qt6Gui|Qt6Widgets|Qt6Svg|Qt6Network|Qt6OpenGL|Qt6OpenGLWidgets) ;; *) rm -f "$f";; esac; done
for f in Qt*.pyd; do case ${f%.pyd} in QtCore|QtGui|QtWidgets|QtSvg|QtNetwork|QtOpenGL|QtOpenGLWidgets) ;; *) rm -f "$f";; esac; done
rm -rf *.pyi *.exe *.lib doc metatypes examples include typesystems glue scripts qml pyside6qml.abi3.dll
find translations -type f ! -name "qtbase_zh_TW.qm" ! -name "qt_zh_TW.qm" -delete
cd plugins; for d in *; do case $d in platforms|imageformats|styles|iconengines|generic) ;; *) rm -rf "$d";; esac; done
rm -f imageformats/qpdf.dll
# 程式本體
cd "$HERE"
cp -r main.py config.json requirements.txt README.md grossing docs "$WORK/payload/app/"
find "$WORK/payload/app" -name "__pycache__" -prune -exec rm -rf {} +
LC_ALL=C.UTF-8 makensis -V2 -DPAYLOAD="$WORK/payload" -DOUTFILE="$OUT/GrossingStation-Setup-$VER.exe" installer/GrossingStation.nsi
ls -la "$OUT"
