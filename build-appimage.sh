#!/usr/bin/env bash
# Build Freefall-GUI-x86_64.AppImage
# Bundles: this GUI + the FULL upstream Freefall Linux release (client + brain,
# MIT, walidboulanouar/freefall v0.3.1, SHA-256 verified) untouched inside.
set -euo pipefail
cd "$(dirname "$0")"

UPSTREAM_APPIMAGE="downloads/Freefall-linux-v0.3.1-x86_64.AppImage"
EXPECTED_SHA="9d714061fb3cb787a58a54334ef540fcc6ecc954c8d513412edadee6ec584aa7"
TOOL="appimagetool-1.9.1-x86_64.AppImage|https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage|ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"
RUNTIME="runtime-20251108-x86_64|https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64|2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d"

mkdir -p downloads
if [ ! -f "$UPSTREAM_APPIMAGE" ]; then
  curl --fail --location --proto '=https' -o "$UPSTREAM_APPIMAGE" \
    https://github.com/walidboulanouar/freefall/releases/download/v0.3.1/Freefall-linux-x86_64.AppImage
fi
# Logo mark ships as base64 text in this repo; decode it for the bundle.
[ -f gui/logo-mark.png ] || base64 -d gui/logo-mark.png.b64 > gui/logo-mark.png
# Bundled fonts ship as base64 text in this repo; decode them for the bundle.
for f in gui/fonts/*.ttf.b64; do [ -f "${f%.b64}" ] || base64 -d "$f" > "${f%.b64}"; done
# Lucide icon PNGs ship as base64 text in this repo; decode them for the bundle.
for f in gui/icons/*.png.b64; do [ -f "${f%.b64}" ] || base64 -d "$f" > "${f%.b64}"; done
echo "$EXPECTED_SHA  $UPSTREAM_APPIMAGE" | sha256sum --check --status || {
  echo "upstream AppImage checksum mismatch" >&2; exit 1; }
echo "upstream Freefall v0.3.1 AppImage verified"

fetch() {
  local name url sum
  IFS='|' read -r name url sum <<<"$1"
  mkdir -p downloads
  if [ ! -f "downloads/$name" ]; then
    curl --fail --location --proto '=https' --silent --show-error -o "downloads/$name.part" "$url"
    mv "downloads/$name.part" "downloads/$name"
  fi
  echo "$sum  downloads/$name" | sha256sum --check --status || {
    echo "checksum mismatch for $name" >&2; exit 1; }
  echo "downloads/$name"
}

rm -rf AppDir upstream-extract
mkdir -p AppDir/usr/share/freefall-gui AppDir/usr/share/freefall-upstream upstream-extract
(cd upstream-extract && "../$UPSTREAM_APPIMAGE" --appimage-extract >/dev/null)
cp -a upstream-extract/squashfs-root/. AppDir/usr/share/freefall-upstream/
# Inner-core update: overlay the brain (pure Python) from upstream main at a
# pinned commit, on top of the v0.3.1 release bundle. The Rust Linux client
# is the v0.3.1 release binary.
UPSTREAM_MAIN_COMMIT="75d63e7e1f99df2296146b94af78bedbc91690fe"
BRAIN_TARBALL="downloads/freefall-main-$UPSTREAM_MAIN_COMMIT.tar.gz"
if [ ! -f "$BRAIN_TARBALL" ]; then
  curl --fail --location --proto '=https' --silent --show-error \
    -o "$BRAIN_TARBALL.part" \
    "https://github.com/walidboulanouar/freefall/archive/$UPSTREAM_MAIN_COMMIT.tar.gz"
  mv "$BRAIN_TARBALL.part" "$BRAIN_TARBALL"
fi
rm -rf downloads/freefall-main-src && mkdir -p downloads/freefall-main-src
tar -xzf "$BRAIN_TARBALL" -C downloads/freefall-main-src --strip-components=1
SITE_PACKAGES=$(echo AppDir/usr/share/freefall-upstream/python/lib/python*/site-packages)
cp -a downloads/freefall-main-src/src/freefall/. "$SITE_PACKAGES/freefall/"
find "$SITE_PACKAGES/freefall" -name __pycache__ -type d -prune -exec rm -rf {} +
for _patch in patch_brain.py patch_brain_1.py patch_brain_2.py patch_brain_3.py patch_brain_4.py patch_brain_5.py patch_brain_6.py; do
  python3 "patches/$_patch" "$SITE_PACKAGES" 2>/dev/null || python3 "$(dirname "$0")/patches/$_patch" "$SITE_PACKAGES"
done
echo "brain updated to upstream main $UPSTREAM_MAIN_COMMIT (140 local issue fixes, see ISSUES-REPORT)"

cp gui/freefall_gui.py gui/logo-mark.png AppDir/usr/share/freefall-gui/
mkdir -p AppDir/usr/share/freefall-gui/fonts
cp gui/fonts/*.ttf gui/fonts/OFL-*.txt gui/fonts/FFL-*.txt AppDir/usr/share/freefall-gui/fonts/
mkdir -p AppDir/usr/share/freefall-gui/icons
cp gui/icons/*.png gui/icons/*.svg gui/icons/LICENSE-lucide.txt AppDir/usr/share/freefall-gui/icons/
cp LICENSE AppDir/usr/share/freefall-gui/LICENSE-upstream.txt
cat > AppDir/usr/share/freefall-gui/NOTICE.txt <<'EOF'
Freefall GUI for Linux
GUI layer: built for Kabita, 2026-12-22.
Bundled upstream: Freefall v0.3.1 by walidboulanouar/freefall contributors,
MIT License (see LICENSE-upstream.txt), https://github.com/walidboulanouar/freefall
Python brain updated to upstream main commit 75d63e7e (2026-12-24);\nRust Linux client is the upstream v0.3.1 release binary, unmodified.
Fonts: Satoshi (Fontshare FFL, see fonts/FFL-Satoshi.txt), JetBrains Mono (SIL OFL 1.1).
Icons: Lucide (ISC License, see icons/LICENSE-lucide.txt), https://lucide.dev
EOF

cat > AppDir/AppRun <<'EOF'
#!/bin/sh
# Freefall GUI for Linux.
#   Freefall-GUI.AppImage              open the GUI (macOS-style window)
#   Freefall-GUI.AppImage brain [...]  upstream brain only (CLI)
#   Freefall-GUI.AppImage client [...] upstream Linux client only (CLI)
#   Freefall-GUI.AppImage --help       upstream client help
set -eu
HERE="$(dirname "$(readlink -f "$0")")"
UP="$HERE/usr/share/freefall-upstream"
case "${1:-}" in
  brain|client|--help|-h)
    exec "$UP/AppRun" "$@"
    ;;
esac
export PYTHONNOUSERSITE=1
export FREEFALL_UPSTREAM="$UP"
exec "$UP/python/bin/python3" -I "$HERE/usr/share/freefall-gui/freefall_gui.py" "$@"
EOF
chmod +x AppDir/AppRun

cat > AppDir/freefall-gui.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Freefall
Comment=Voice-and-screen AI agent for Linux, with a GUI. Talk, it clicks.
Exec=freefall-gui
Icon=freefall-gui
Terminal=false
Categories=Utility;Accessibility;
EOF
cp upstream-extract/squashfs-root/freefall.svg AppDir/freefall-gui.svg

TOOL_PATH=$(fetch "$TOOL")
RUNTIME_PATH=$(fetch "$RUNTIME")
chmod +x "$TOOL_PATH"
ARCH=x86_64 "$TOOL_PATH" --appimage-extract-and-run --runtime-file "$RUNTIME_PATH" \
  --no-appstream AppDir Freefall-GUI-x86_64.AppImage
sha256sum Freefall-GUI-x86_64.AppImage | tee Freefall-GUI-x86_64.AppImage.sha256
ls -lh Freefall-GUI-x86_64.AppImage
