#!/bin/sh
# Build ScreenScribe.app and sign it with a stable identity.
#
# Why sign: unsigned (ad-hoc) builds are identified by a hash of the binary,
# which changes on every rebuild, so macOS forgets the Screen Recording
# permission each time. Signing with the same certificate keeps the
# permission across rebuilds.
#
# One-time setup: Keychain Access → Certificate Assistant → Create a Certificate…
#   Name: Screen Scribe Dev · Identity Type: Self-Signed Root · Certificate Type: Code Signing
#
# Usage (from anywhere): sh packaging/build.sh
set -e
cd "$(dirname "$0")"

IDENTITY="Screen Scribe Dev"

uv run pyside6-deploy -c pysidedeploy.spec --no-install -f

if security find-identity -p codesigning | grep -q "\"$IDENTITY\""; then
    # Sign only the app bundle (no --deep): the Screen Recording permission is
    # tied to the app's own signature, and the bundled Qt libraries keep the
    # ad-hoc signatures Nuitka gave them. --deep re-signs every library and
    # needs the private key (= a keychain password prompt) once per file.
    codesign --force --sign "$IDENTITY" ScreenScribe.app
    echo "Signed with \"$IDENTITY\":"
    codesign -dr - ScreenScribe.app 2>&1 | tail -1
else
    echo "WARNING: no \"$IDENTITY\" code-signing certificate found; app is ad-hoc signed."
    echo "macOS will ask for Screen Recording permission again after every rebuild."
fi
