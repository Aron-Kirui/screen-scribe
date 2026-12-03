#!/bin/sh
# Pack ScreenScribe.app into a disk image to share: Screen-Scribe-<version>.dmg
#
# The image holds "Screen Scribe.app" and a shortcut to Applications, so
# people install by dragging one onto the other.
#
# Usage (after sh packaging/build.sh): sh packaging/make_dmg.sh
set -e
cd "$(dirname "$0")"

APP="ScreenScribe.app"
VERSION=$(grep -m1 '^version' ../pyproject.toml | cut -d'"' -f2)
DMG="Screen-Scribe-$VERSION.dmg"

if [ ! -d "$APP" ]; then
    echo "No $APP here. Build it first: sh packaging/build.sh"
    exit 1
fi

STAGE=$(mktemp -d)  # per-user temp folder, removed on exit
trap 'rm -rf "$STAGE"' EXIT
# ditto copies the bundle exactly (signature and attributes included).
ditto "$APP" "$STAGE/Screen Scribe.app"
ln -s /Applications "$STAGE/Applications"

rm -f "$DMG"
hdiutil create -volname "Screen Scribe" -srcfolder "$STAGE" -fs HFS+ -format UDZO -quiet "$DMG"
echo "Created packaging/$DMG ($(du -h "$DMG" | cut -f1))"
echo "Check it: hdiutil verify packaging/$DMG"
