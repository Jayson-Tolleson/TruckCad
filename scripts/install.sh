#!/usr/bin/env bash
set -Eeuo pipefail

# Unified GeoParametric3D + TruckCAD installer.
# Run as the normal application owner, not with sudo.

if [[ "$(id -u)" -eq 0 ]]; then
  echo "ERROR: Run this installer as the GeoParametric3D application user, not root." >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DEST="${1:-$HOME/GeoParametric3D}"
DEST="$(python3 - "$DEST" <<'PY'
import os, sys
print(os.path.abspath(os.path.expanduser(sys.argv[1])))
PY
)"
APP_ROOT_REAL="$(realpath "$APP_ROOT")"
DEST_REAL="$(realpath -m "$DEST")"
[[ "$APP_ROOT_REAL" != "$DEST_REAL" ]] || {
  echo "Run the distribution installer from the extracted package folder, not from inside the installed GeoParametric3D tree." >&2
  exit 2
}
WEB_PYTHON="${GP3D_WEB_PYTHON:-$HOME/Jay/bin/python}"
CAD_PYTHON="$DEST/.venv/bin/python"
STAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP="$HOME/GeoParametric3D_pre_TruckCAD_${STAMP}.tar.gz"

fail() { echo "ERROR: $*" >&2; exit 1; }

[[ -f "$APP_ROOT/src/server/app.py" ]] || fail "Installer payload is incomplete: $APP_ROOT"
[[ -f "$APP_ROOT/src/truckcad/cad_worker.py" ]] || fail "CadQuery worker bridge is missing from payload"
[[ -x "$WEB_PYTHON" ]] || fail "Existing GeoParametric3D web interpreter not found: $WEB_PYTHON (set GP3D_WEB_PYTHON if it is elsewhere)"
[[ -f "$APP_ROOT/projects/TruckCAD_GM_4x4_Starter.truckcad" ]] || fail "Starter TruckCAD project is missing"

if [[ -L "$DEST" ]]; then
  fail "Destination is a symlink; refusing to install through it: $DEST"
fi
if [[ -e "$DEST" ]]; then
  [[ -d "$DEST" ]] || fail "Destination exists and is not a directory: $DEST"
  DEST_OWNER="$(stat -c '%U' "$DEST")"
  ME="$(id -un)"
  [[ "$DEST_OWNER" == "$ME" ]] || fail "Destination is owned by '$DEST_OWNER'; run the installer as that owner or repair ownership deliberately."
fi

printf '\nGeoParametric3D + TruckCAD unified installer\n'
printf 'Destination: %s\n' "$DEST"
printf 'Web runtime: %s\n' "$WEB_PYTHON"
printf 'CadQuery runtime: %s\n' "$CAD_PYTHON"
printf '\nThis installer preserves the existing systemd unit and Nginx configuration.\n'

# Validate the packaged source before touching the destination.
python3 "$APP_ROOT/scripts/verify_distribution.py"

# Validate the existing platform Python without changing its packages.
"$WEB_PYTHON" - <<'PY'
import importlib
required = ("quart", "hypercorn", "numpy", "trimesh", "OCP")
missing = []
for name in required:
    try:
        importlib.import_module(name)
        print(f"OK  web runtime: {name}")
    except Exception as exc:
        missing.append(f"{name}: {exc}")
if missing:
    raise SystemExit("Missing existing platform dependencies:\n  " + "\n  ".join(missing))
PY

# Create a rollback archive of the pre-existing application source/data metadata.
# Large, independently-managed runtime data and environments are preserved in place.
if [[ -d "$DEST" ]] && [[ -n "$(find "$DEST" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
  echo "Creating pre-install backup: $BACKUP"
  tar -czf "$BACKUP" \
    --exclude='./.venv' \
    --exclude='./instance' \
    --exclude='./backups' \
    --exclude='./.git' \
    --exclude='*/__pycache__' \
    --exclude='*.pyc' \
    -C "$DEST" .
fi

mkdir -p "$DEST"
# Overlay the complete packaged release. This does not delete unknown/user files.
cp -a "$APP_ROOT/." "$DEST/"
mkdir -p \
  "$DEST/instance/truckcad_projects" \
  "$DEST/projects" \
  "$DEST/deliverables" \
  "$DEST/reports" \
  "$DEST/backups"

# Preserve user-owned runtime data; ensure the new directories are writable.
chmod u+rwx "$DEST" "$DEST/instance" "$DEST/instance/truckcad_projects" "$DEST/projects" "$DEST/deliverables"

# Build/repair the isolated CadQuery environment only. Never modify Jay/.
if [[ ! -x "$CAD_PYTHON" ]]; then
  echo "Creating isolated CadQuery virtual environment..."
  python3 -m venv "$DEST/.venv" || fail "Could not create .venv. Install python3-venv and rerun."
fi

CAD_OK=0
if "$CAD_PYTHON" - <<'PY' >/dev/null 2>&1
import cadquery as cq, trimesh
assert cq.__version__ == "2.8.0", cq.__version__
PY
then
  CAD_OK=1
fi
if [[ "$CAD_OK" -ne 1 ]]; then
  echo "Installing pinned CadQuery worker dependencies into $DEST/.venv ..."
  "$CAD_PYTHON" -m pip install -r "$DEST/requirements-cadquery-worker.txt"
fi

if ! "$CAD_PYTHON" -m pip check; then
  echo "WARNING: pip reports dependency conflicts in the CadQuery worker environment." >&2
  echo "The installer will continue only after the CadQuery import/B-rep check and TruckCAD tests below pass." >&2
fi

# Verify web app import using the existing application runtime.
(
  cd "$DEST"
  GP3D_WEB_PYTHON="$WEB_PYTHON" PYTHONPATH="$DEST${PYTHONPATH:+:$PYTHONPATH}" \
    "$DEST/scripts/check_runtime.sh"
)

# Verify geometry worker and complete TruckCAD regression suite.
(
  cd "$DEST"
  GP3D_CADQUERY_PYTHON="$CAD_PYTHON" "$DEST/scripts/check_cad_worker.sh"
  PYTHONPATH="$DEST${PYTHONPATH:+:$PYTHONPATH}" \
    "$CAD_PYTHON" -m unittest discover -s tests -v
)

# Verify the actual reference STEP can be inspected by the isolated worker.
if [[ -f "$DEST/deliverables/TruckCAD_HM290_NP205_Full_Drivetrain_v9_1.step" ]]; then
  (
    cd "$DEST"
    PYTHONPATH="$DEST${PYTHONPATH:+:$PYTHONPATH}" \
      "$CAD_PYTHON" -m src.truckcad.cad_worker inspect-step \
      "$DEST/deliverables/TruckCAD_HM290_NP205_Full_Drivetrain_v9_1.step" \
      > "$DEST/reports/reference_drivetrain_inspection.json"
  )
fi

# Check the existing service's identity and path; never rewrite its unit or Nginx.
SERVICE_OK=0
if command -v systemctl >/dev/null 2>&1 && systemctl list-unit-files geoparametric3d.service --no-legend 2>/dev/null | grep -q 'geoparametric3d.service'; then
  SVC_USER="$(systemctl show geoparametric3d.service -p User --value 2>/dev/null || true)"
  SVC_DIR="$(systemctl show geoparametric3d.service -p WorkingDirectory --value 2>/dev/null || true)"
  SVC_EXEC="$(systemctl show geoparametric3d.service -p ExecStart --value 2>/dev/null || true)"
  echo
  echo "Existing systemd service detected:"
  echo "  User: $SVC_USER"
  echo "  WorkingDirectory: $SVC_DIR"
  echo "  ExecStart: $SVC_EXEC"
  if [[ "$SVC_DIR" == "$DEST" && ( -z "$SVC_USER" || "$SVC_USER" == "$(id -un)" ) && "$SVC_EXEC" == *"$WEB_PYTHON"* ]]; then
    SERVICE_OK=1
  else
    echo "WARNING: Existing service path/user differs from this install. No service changes made."
  fi
fi

printf '\n============================================================\n'
printf 'INSTALLATION CHECKS PASSED\n'
printf 'GeoParametric3D + TruckCAD installed at: %s\n' "$DEST"
printf 'Web runtime retained: %s\n' "$WEB_PYTHON"
printf 'CadQuery worker: %s\n' "$CAD_PYTHON"
printf 'Starter project: %s\n' "$DEST/projects/TruckCAD_GM_4x4_Starter.truckcad"
[[ -f "$BACKUP" ]] && printf 'Pre-install backup: %s\n' "$BACKUP"
printf 'Nginx configuration: unchanged\n'
printf 'systemd unit file: unchanged\n'
printf '============================================================\n'

if [[ "$SERVICE_OK" -eq 1 ]] && [[ -t 0 ]]; then
  read -r -p "Restart geoparametric3d.service now? [Y/n] " answer
  answer="${answer:-Y}"
  if [[ "$answer" =~ ^[Yy]$ ]]; then
    sudo systemctl restart geoparametric3d.service
    sudo systemctl --no-pager --full status geoparametric3d.service
  else
    echo "Not restarted. Run: sudo systemctl restart geoparametric3d.service"
  fi
else
  echo "When ready, restart the existing service with:"
  echo "  sudo systemctl restart geoparametric3d.service"
fi
