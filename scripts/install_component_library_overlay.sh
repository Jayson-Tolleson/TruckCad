#!/usr/bin/env bash
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="${GP3D_HOME:-$HOME/GeoParametric3D}"
WEB_PYTHON="${GP3D_WEB_PYTHON:-$HOME/Jay/bin/python}"

[[ -d "$DEST/src/server" && -d "$DEST/src/client" ]] || {
  echo "GeoParametric3D source tree not found at: $DEST" >&2; exit 2;
}
[[ -w "$DEST/src/server" && -w "$DEST/src/client" ]] || {
  echo "Target is not writable by the current user. Run as the GeoParametric3D owner; do not use sudo." >&2; exit 2;
}

# Refuse to overwrite a live source tree that is not exactly the package baseline.
expected_app="50700cf4b70ba64dfba1c173d32c922362920c2e6014149fbc876afd0da1078b"
expected_html="7f904be407b9194709196468757e76f20186f4f0669ea4cbb7ba97a8736f82b7"
actual_app="$(sha256sum "$DEST/src/server/app.py" | awk '{print $1}')"
actual_html="$(sha256sum "$DEST/src/client/index.html" | awk '{print $1}')"
if [[ "$actual_app" != "$expected_app" || "$actual_html" != "$expected_html" ]]; then
  echo "SOURCE BASELINE MISMATCH — no files were changed." >&2
  echo "app.py expected $expected_app; found $actual_app" >&2
  echo "index.html expected $expected_html; found $actual_html" >&2
  echo "Use the newest source package or reconcile these two files before applying this overlay." >&2
  exit 3
fi

stamp="$(date +%Y%m%d_%H%M%S)"
backup="$HOME/GeoParametric3D_component_library_pre_${stamp}.tar.gz"
backup_items=(src/server/app.py src/client/index.html)
for item in src/component_library src/client/js/component_library_ui.js tests/test_component_library.py docs/COMPONENT_LIBRARY_V1.md README_COMPONENT_LIBRARY_V1.md; do
  [[ ! -e "$DEST/$item" ]] || backup_items+=("$item")
done
tar -czf "$backup" -C "$DEST" "${backup_items[@]}"

echo "Backup: $backup"
mkdir -p "$DEST/src/component_library" "$DEST/src/client/js" "$DEST/tests" "$DEST/docs"
cp -a "$SRC/src/component_library/." "$DEST/src/component_library/"
install -m 0644 "$SRC/src/server/app.py" "$DEST/src/server/app.py"
install -m 0644 "$SRC/src/client/index.html" "$DEST/src/client/index.html"
install -m 0644 "$SRC/src/client/js/component_library_ui.js" "$DEST/src/client/js/component_library_ui.js"
install -m 0644 "$SRC/tests/test_component_library.py" "$DEST/tests/test_component_library.py"
install -m 0644 "$SRC/docs/COMPONENT_LIBRARY_V1.md" "$DEST/docs/COMPONENT_LIBRARY_V1.md"
install -m 0644 "$SRC/README_COMPONENT_LIBRARY_V1.md" "$DEST/README_COMPONENT_LIBRARY_V1.md"

node --check "$DEST/src/client/js/component_library_ui.js"
if [[ -x "$DEST/.venv/bin/python" ]]; then
  (cd "$DEST" && "$DEST/.venv/bin/python" -m unittest tests.test_component_library -v)
fi
if [[ -x "$WEB_PYTHON" ]]; then
  PYTHONPATH="$DEST${PYTHONPATH:+:$PYTHONPATH}" "$WEB_PYTHON" - <<'PY'
from src.server.app import app
rules = {rule.rule for rule in app.url_map.iter_rules()}
required = {
    "/api/component-library/status",
    "/api/component-library/search",
    "/api/component-library/acquire",
}
missing = required - rules
if missing:
    raise SystemExit(f"Component Library routes missing: {sorted(missing)}")
print(f"OK: Quart app imported; {len(rules)} routes registered; Component Library API ready.")
PY
else
  echo "WARNING: web runtime not found at $WEB_PYTHON; run scripts/check_runtime.sh manually with GP3D_WEB_PYTHON set."
fi

echo "Component Library overlay installed. No service restart was performed."
echo "After reviewing the checks, restart geoparametric3d.service using your normal procedure."
