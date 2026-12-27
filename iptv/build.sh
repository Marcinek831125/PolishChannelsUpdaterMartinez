#!/bin/sh
set -eu
cd "$(dirname "$0")"
pkg=enigma2-plugin-extensions-martineziptv
ver=$(python3 -B -c "from MartinezIPTV.updates import VERSION;print(VERSION)")
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
dest="$stage/usr/lib/enigma2/python/Plugins/Extensions/MartinezIPTV"
mkdir -p "$dest" "$stage/DEBIAN"
cp MartinezIPTV/*.py MartinezIPTV/*.png "$dest/"
chmod 755 "$stage" "$stage/DEBIAN"
chmod 644 "$dest"/*
cat > "$stage/DEBIAN/control" <<EOF
Package: $pkg
Version: $ver
Architecture: all
Maintainer: Martinez
Section: extra
Priority: optional
Depends: enigma2, python3-core
Description: Martinez IPTV - live M3U, XMLTV and channel catch-up for Enigma2
EOF
mkdir -p dist
dpkg-deb --root-owner-group -Zgzip -z9 --build "$stage" "dist/${pkg}_${ver}_all.ipk"
sha256sum "dist/${pkg}_${ver}_all.ipk"
