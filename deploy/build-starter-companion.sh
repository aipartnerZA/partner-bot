#!/usr/bin/env bash
# Assemble the first-run web UI without publishing the repo or node_modules.
set -euo pipefail
if [[ $# != 1 ]]; then printf 'Usage: %s NEW_WEB_ROOT\n' "$0" >&2; exit 2; fi
repo=$(cd -- "$(dirname -- "$0")/.." && pwd)
destination=$(realpath -m -- "$1")
if [[ -e "$1" || -L "$1" || -e "$destination" || ! -d "$(dirname -- "$destination")" ]]; then
    printf 'Destination must not exist and its parent must exist: %s\n' "$1" >&2
    exit 2
fi
stage=$(mktemp -d -- "$(dirname -- "$destination")/.starter.XXXXXX")
trap 'if [[ -d "$stage" ]]; then rm -r -- "$stage"; fi' EXIT
python3 - "$repo" "$stage" <<'PY'
import json
import shutil
import sys
from pathlib import Path

repo, stage = map(Path, sys.argv[1:])
characters = repo / 'characters'
source = characters / 'companion'
three = characters / 'node_modules/three'
lock = json.loads((characters / 'package-lock.json').read_text())
version = json.loads((three / 'package.json').read_text())['version']
assert version == lock['packages']['node_modules/three']['version'], 'Run npm --prefix characters ci first'
for name in ('index.html', 'companion.css', 'starter-still.webp'):
    shutil.copyfile(source / name, stage / name)
fonts = stage / 'fonts'
fonts.mkdir()
for name in ('nunito-latin-v32.woff2', 'nunito-OFL.txt'):
    shutil.copyfile(source / 'fonts' / name, fonts / name)
for name in ('companion.js', 'starter-companion.js'):
    text = (source / name).read_text()
    old = "'../node_modules/three/build/three.module.js'"
    assert text.count(old) == 1, f'Unexpected import in {name}'
    (stage / name).write_text(text.replace(old, "'./vendor/three.module.js'"))
vendor = stage / 'vendor'
vendor.mkdir()
for name in ('three.module.js', 'three.core.js'):
    shutil.copyfile(three / 'build' / name, vendor / name)
shutil.copyfile(three / 'LICENSE', vendor / 'three-LICENSE.txt')
for path in (stage, *stage.rglob('*')):
    path.chmod(0o755 if path.is_dir() else 0o644)
PY
mv -Tn -- "$stage" "$destination"
test ! -d "$stage"
