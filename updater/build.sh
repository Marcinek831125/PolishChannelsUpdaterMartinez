#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 -B test.py
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/data/usr/lib/enigma2/python/Plugins/Extensions" "$tmp/control"
cp -R MartinezUpdater "$tmp/data/usr/lib/enigma2/python/Plugins/Extensions/"
cp control postinst "$tmp/control/"
chmod 755 "$tmp/control/postinst"
output="$PWD/$(awk '/^Package:/{print $2}' control)_$(awk '/^Version:/{print $2}' control)_all.ipk"
cd "$tmp"
printf '2.0\n' > debian-binary
tar --owner=0 --group=0 -czf control.tar.gz -C control .
tar --owner=0 --group=0 -czf data.tar.gz -C data .
ar rcs "$output" debian-binary control.tar.gz data.tar.gz
sha256sum "$output"
