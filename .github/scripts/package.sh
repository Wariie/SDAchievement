#!/usr/bin/env bash
# Assemble the Decky plugin zip from an already-built frontend (dist/).
# Usage: .github/scripts/package.sh [output_dir]   (default: out)
# Produces: <output_dir>/<PluginName>-v<version>.zip and a matching .sha256 file.
set -euo pipefail

cd "$(dirname "$0")/../.."

OUT_DIR="${1:-out}"
NAME="$(node -p "require('./plugin.json').name")"
VERSION="$(node -p "require('./package.json').version")"
ZIP_NAME="${NAME}-v${VERSION}.zip"

if [[ ! -f dist/index.js ]]; then
  echo "dist/index.js not found - run 'pnpm build' first" >&2
  exit 1
fi
if [[ ! -f py_modules/externals/cachetools/src/cachetools/__init__.py ]]; then
  echo "cachetools submodule missing - run 'git submodule update --init'" >&2
  exit 1
fi

STAGE_ROOT="${OUT_DIR}/stage"
STAGE="${STAGE_ROOT}/${NAME}"
rm -rf "$STAGE_ROOT" "${OUT_DIR:?}/${ZIP_NAME}" "${OUT_DIR}/${ZIP_NAME}.sha256"
mkdir -p "$STAGE"

# Plugin layout expected by Decky Loader
cp -r dist "$STAGE/dist"
cp main.py plugin.json package.json LICENSE README.md "$STAGE/"
cp -r py_modules "$STAGE/py_modules"

# Strip anything that is not needed at runtime
find "$STAGE" -name '__pycache__' -type d -prune -exec rm -rf {} +
find "$STAGE" -name '*.pyc' -delete
CT="$STAGE/py_modules/externals/cachetools"
rm -rf "$CT/.git" "$CT/.github" "$CT/tests" "$CT/docs" "$CT/tox.ini" "$CT/setup.py" "$CT/setup.cfg" \
       "$CT/MANIFEST.in" "$CT/pyproject.toml" "$CT/.gitignore" "$CT/.readthedocs.yaml"
rm -f "$STAGE/py_modules/.keep"

(cd "$STAGE_ROOT" && zip -qr -X "../${ZIP_NAME}" "$NAME")
(cd "$OUT_DIR" && sha256sum "$ZIP_NAME" > "${ZIP_NAME}.sha256")
rm -rf "$STAGE_ROOT"

echo "Built ${OUT_DIR}/${ZIP_NAME}"
cat "${OUT_DIR}/${ZIP_NAME}.sha256"

if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
  {
    echo "zip_name=${ZIP_NAME}"
    echo "version=${VERSION}"
    echo "name=${NAME}"
  } >> "$GITHUB_OUTPUT"
fi
