#!/usr/bin/env bash
# Sign a verified unsigned APK after Gradle has finished. No key material in builds.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
if [[ $# -ne 2 ]]; then
  echo "Usage: tool/sign-release.sh <absolute unsigned APK path> <absolute output directory>" >&2
  exit 2
fi
input=$1
out=$2
[[ "$input" == /* && -f "$input" && "$out" == /* ]] || exit 2
: "${SIGNING_DIRECTORY:?Set SIGNING_DIRECTORY to a private directory outside the checkout}"
: "${ANDROID_HOME:?Set ANDROID_HOME to the Android SDK}"
tools="$ANDROID_HOME/build-tools/35.0.0"
key="$SIGNING_DIRECTORY/android-release.p12"
pass="$SIGNING_DIRECTORY/store.pass"
pin=3fc7a031c9ef9cbe830f55cbf7545b536d9a16adbda71443477e6ab01d24c28a
[[ -f "$key" && -s "$pass" ]] || { echo "Release key missing" >&2; exit 1; }
cert=$(keytool -exportcert -keystore "$key" -alias luck-bunny -storepass:file "$pass" | sha256sum | cut -d' ' -f1)
[[ "$cert" == "$pin" ]] || { echo "Unexpected release signing certificate" >&2; exit 1; }

release=$(awk '/^version: / {print $2}' pubspec.yaml)
[[ "$release" =~ ^([0-9]+\.[0-9]+\.[0-9]+)\+([1-9][0-9]*)$ ]]
name=${BASH_REMATCH[1]}
code=${BASH_REMATCH[2]}
mkdir -p "$out"
apk="$out/Luck-Bunny-$name.apk"
[[ ! -e "$apk" ]] || { echo "Refusing to replace $apk" >&2; exit 1; }
work=$(mktemp -d "$out/.sign.XXXXXXXX")
trap 'rm -f "$work/app.apk" "$work/report"; rmdir "$work"' EXIT
"$tools/aapt" dump badging "$input" > "$work/report"
grep -F "package: name='app.luckbunny.mobile' versionCode='$code' versionName='$name'" "$work/report"
if grep -q '^application-debuggable' "$work/report" || "$tools/apksigner" verify "$input" >/dev/null 2>&1; then
  echo "Expected a non-debuggable, unsigned APK" >&2
  exit 1
fi
"$tools/zipalign" -c 4 "$input"
"$tools/apksigner" sign --ks "$key" --ks-key-alias luck-bunny \
  --ks-pass "file:$pass" --v4-signing-enabled false --out "$work/app.apk" "$input"
"$tools/apksigner" verify --verbose --print-certs "$work/app.apk" > "$work/report"
grep -Fx "Signer #1 certificate SHA-256 digest: $pin" "$work/report"
grep -Fx 'Verified using v2 scheme (APK Signature Scheme v2): true' "$work/report"
mv "$work/app.apk" "$apk"
sha256sum "$apk"
