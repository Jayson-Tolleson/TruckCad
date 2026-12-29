#!/usr/bin/env bash
set -Eeuo pipefail

# Safe staging installer for GeoParametric3D + TruckCAD vNext.
# Never installs to the live ~/GeoParametric3D path.
if [[ "$(id -u)" -eq 0 ]]; then
  echo "ERROR: Run as the application owner, not root." >&2
  exit 2
fi
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DEST="${1:-$HOME/GeoParametric3D-vNext}"
DEST="$(realpath -m -- "$DEST")"
LIVE="$(realpath -m -- "$HOME/GeoParametric3D")"
case "$DEST" in
  "$LIVE"|"$LIVE"/*)
    echo "ERROR: Staging destination must not be the live GeoParametric3D tree or a child of it." >&2
    echo "Use the separately documented production activation command only after staging checks pass." >&2
    exit 2
    ;;
esac
if [[ -e "$DEST" && -n "$(find "$DEST" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]]; then
  echo "ERROR: Staging destination already exists and is not empty: $DEST" >&2
  echo "Move it aside or choose a new staging path; this script will not merge stale files." >&2
  exit 2
fi
[[ -f "$ROOT/scripts/install.sh" ]] || { echo "ERROR: Unified installer missing." >&2; exit 2; }
[[ -f "$ROOT/src/component_library/repository.py" ]] || { echo "ERROR: Component library source missing." >&2; exit 2; }
[[ -f "$ROOT/src/truckcad/electrical/core.py" ]] || { echo "ERROR: Electrical Workbench source missing." >&2; exit 2; }
printf 'Staging vNext at: %s\n' "$DEST"
printf 'Live application remains: %s\n' "$LIVE"
printf 'Nginx and systemd will not be changed by this staging step.\n\n'
exec bash "$ROOT/scripts/install.sh" "$DEST"
