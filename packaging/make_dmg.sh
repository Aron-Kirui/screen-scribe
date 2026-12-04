#!/bin/sh
# Pack ScreenScribe.app into a disk image to share: Screen-Scribe.dmg
#
# No version in the file name on purpose: the README's download link
# (releases/latest/download/Screen-Scribe.dmg) then always gets the newest
# release. The version is on the release page and inside the app.
#
# The image holds "Screen Scribe.app" and a shortcut to Applications, so
# people install by dragging one onto the other.
#
# Usage (after sh packaging/build.sh): sh packaging/make_dmg.sh
set -e
cd "$(dirname "$0")"

APP="ScreenScribe.app"
VERSION=$(grep -m1 '^version' ../pyproject.toml | cut -d'"' -f2)
DMG="Screen-Scribe.dmg"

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
echo "Created packaging/$DMG for version $VERSION ($(du -h "$DMG" | cut -f1))"
echo "Check it: hdiutil verify packaging/$DMG"
