#!/usr/bin/env bash
set -euo pipefail
umask 022
[[ $# == 0 || ( $# == 1 && $1 == --stage-only ) ]]
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
src="$repo/characters"
three="$src/node_modules/three"
ids=(kiln spool pleat brine selvedge tally rook orrery sorrel cairn)
install -d -m 0755 /srv/bot /srv/partner-bot-gallery/releases
release=$(mktemp -d /srv/partner-bot-gallery/releases/preview-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX)
mkdir "$release/.staging"
trap 'if [[ -d "$release/.staging" ]]; then rm -rf -- "$release"; fi' EXIT
stage="$release/site"
install -d -m 0755 "$stage"
install -m 0644 "$src/"{index.html,preview.css,preview.js,catalogue.js,studio.js} "$stage/"
# Kiln loads its original GLB using GLTFLoader and two transitive helpers.
three_files=(LICENSE build/three.module.js build/three.core.js
  examples/jsm/environments/RoomEnvironment.js examples/jsm/loaders/GLTFLoader.js
  examples/jsm/utils/BufferGeometryUtils.js examples/jsm/utils/SkeletonUtils.js)
for file in "${three_files[@]}"; do
  install -D -m 0644 "$three/$file" "$stage/node_modules/three/$file"
done
for id in "${ids[@]}"; do
  project="$src/projects/$id"
  target="$stage/projects/$id"
  install -d -m 0755 "$target"
  install -m 0644 "$project/character.js" "$target/"
  for part in assets runtime; do
    if [[ -d "$project/$part" && ! -L "$project/$part" ]]; then
      rsync -r --prune-empty-dirs --chmod=D755,F644 --exclude='.*' --include='*/' \
        --include='*.glb' --include='*.png' --include='*.webp' --include='*.js' \
        --exclude='*' "$project/$part/" "$target/$part/"
    fi
  done
done
if [[ -e /srv/bot/gallery && ! -L /srv/bot/gallery ]]; then
  printf 'Refusing to overwrite a non-release directory\n' >&2
  exit 1
fi
chmod 0755 "$release"
(cd "$stage" && sha256sum index.html preview.js catalogue.js studio.js preview.css)
if [[ ${1:-} == --stage-only ]]; then
  rmdir "$release/.staging"
  printf 'Staged %s\n' "$stage"
  exit 0
fi
ln -s -- "$stage" "$release/.next"
mv -Tf -- "$release/.next" /srv/bot/gallery
rmdir "$release/.staging"
printf 'Published %s\n' "$stage"
