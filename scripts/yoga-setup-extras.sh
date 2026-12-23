#!/bin/sh
# Optional Alpine extras installer for Space Grade Linux on Yoga 83QR.
#
# The ENTIRE core sgl-space-lab suite (all 6 GTK3+Cairo simulators, telemetry bus,
# terminal dashboards, 12 labs, and 6 anomalies) runs with ZERO extra packages
# beyond what host/desktop already installs in /opt/alpine.
#
# Run this script INSIDE Alpine `box` (as root on SGL: `su -`, then `box`)
# only if you want to unlock:
#   - C11 flight kernels & ARM64 benchmarks (gcc, musl-dev, make)
#   - Optional NumPy & pytest acceleration (py3-numpy, py3-pytest)
#   - Linux systems inspection tools for Labs 01-02 & 12 (strace, procps, file)
#
# Safety: This script ONLY runs `apk add` inside Alpine. It never touches
# partitions, LUKS, kernels, or SGL host configs.

set -eu

if [ ! -f /etc/alpine-release ]; then
    echo "error: This script must be run inside the Alpine environment (/opt/alpine)." >&2
    echo "On the Yoga 83QR:" >&2
    echo "  1. Become root:   su -" >&2
    echo "  2. Enter Alpine:  box" >&2
    echo "  3. Run:           /home/yoga/sgl-space-lab/scripts/yoga-setup-extras.sh" >&2
    exit 1
fi

if [ "$(id -u)" -ne 0 ]; then
    echo "error: Run as root inside Alpine `box` so apk can install packages." >&2
    exit 1
fi

echo "==> Alpine $(cat /etc/alpine-release) ($(uname -m))"
echo "==> Ensuring core GUI/Python packages + optional C11 & science tools..."

# Core packages (already present if host/desktop was set up)
CORE_PKGS="python3 py3-gobject3 py3-cairo gtk+3.0 adwaita-icon-theme font-dejavu"

# Optional dev/science/learning packages
EXTRA_PKGS="gcc musl-dev make py3-numpy py3-pytest strace procps-ng less"

apk update
apk add --no-cache $CORE_PKGS

echo "==> Installing optional C11, scientific, and Linux inspection packages..."
for pkg in $EXTRA_PKGS; do
    if apk add --no-cache "$pkg"; then
        echo "  [ok] $pkg"
    else
        echo "  [warn] optional package '$pkg' not available in this Alpine mirror; skipping."
    fi
done

echo ""
echo "Done! Exit 'box' back to your 'yoga' desktop user and build the C kernels with:"
echo "  cd ~/sgl-space-lab && sgl-alpine make c-kernels && ./space-lab bench"
