#!/bin/sh
# Install a user-local desktop launcher and Cosmic Blue icon for Xfce appfinder
# (accessible by tapping the Super/Windows key via sgl-superkey).
# Writes ONLY under $HOME/.local/share/ — requires no root and touches no system files.

set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
APPS_DIR="$HOME/.local/share/applications"
ICONS_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"

mkdir -p "$APPS_DIR" "$ICONS_DIR"

cat > "$ICONS_DIR/sgl-space-lab.svg" <<'EOF'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">
  <defs>
    <radialGradient id="bg" cx="50%" cy="45%" r="60%">
      <stop offset="0%" stop-color="#1a2c5e"/>
      <stop offset="100%" stop-color="#0b1226"/>
    </radialGradient>
    <linearGradient id="ring" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#7eb3ff"/>
      <stop offset="100%" stop-color="#3d6fd8"/>
    </linearGradient>
  </defs>
  <rect x="6" y="6" width="116" height="116" rx="24" fill="url(#bg)" stroke="#4f86f7" stroke-width="4"/>
  <ellipse cx="64" cy="64" rx="46" ry="20" transform="rotate(-24 64 64)" fill="none" stroke="url(#ring)" stroke-width="4"/>
  <circle cx="64" cy="64" r="18" fill="#4f86f7"/>
  <path d="M53 56 A18 18 0 0 1 77 73 A18 18 0 0 1 53 56 Z" fill="#121b38" opacity="0.35"/>
  <circle cx="101" cy="48" r="7" fill="#dbe6ff"/>
  <circle cx="28" cy="30" r="2.2" fill="#dbe6ff" opacity="0.8"/>
  <circle cx="96" cy="96" r="1.8" fill="#7eb3ff" opacity="0.9"/>
  <circle cx="34" cy="94" r="1.5" fill="#dbe6ff" opacity="0.6"/>
</svg>
EOF

cat > "$APPS_DIR/sgl-space-lab.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Space Lab (SGL)
GenericName=Space Simulation & Learning Suite
Comment=Orbital mechanics, thrust, rockets, ADCS, and flight-software labs
Exec=$SCRIPT_DIR/space-lab gui
Icon=sgl-space-lab
Terminal=false
Categories=Science;Education;Physics;
Keywords=space;orbit;rocket;physics;linux;sgl;simulation;
StartupNotify=true
EOF

chmod 644 "$APPS_DIR/sgl-space-lab.desktop" "$ICONS_DIR/sgl-space-lab.svg"

echo "Installed user-local launcher:"
echo "  $APPS_DIR/sgl-space-lab.desktop"
echo "  $ICONS_DIR/sgl-space-lab.svg"
echo "Tap Super (Windows key) to launch 'Space Lab (SGL)' from xfce4-appfinder."
