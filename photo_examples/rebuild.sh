#!/usr/bin/env bash
# Rebuild one of the two museum studies from the bundled photograph.
set -euo pipefail
if [[ $# != 2 || ( "$1" != red && "$1" != cup ) ]]; then
    printf 'Usage: %s red|cup NEW_DIRECTORY\n' "$0" >&2
    exit 2
fi
root=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
case "$2" in
    /*) out=$2 ;;
    *) out=$PWD/$2 ;;
esac
if [[ -e "$out" || -L "$out" ]]; then
    echo "Choose a new output directory" >&2
    exit 2
fi
photo_python=${PHOTO_PYTHON:-/usr/bin/python3}
"$photo_python" -B "$root/photo_profile.py" "$root/gallery/assets/$1/reference.jpg" \
    "$root/photo_examples/$1.json" "$out" --resolution 384 --samples 4
base=(blender -b --factory-startup --disable-autoexec --offline-mode)
"${base[@]}" "$out/model/profile.blend" --python-exit-code 1 \
    -P "$root/photo_examples/finish.py" -- "$1" "$out/finished" 1280 32
cd -- "$out/finished"
"${base[@]}" "$PWD/profile.blend" --python-exit-code 1 \
    -P "$root/modeling/revolve.py" -- verify 0
test -s reopen.json && test -s detail.png && test -s profile.glb
printf 'Reopened and verified: %s\n' "$PWD"
