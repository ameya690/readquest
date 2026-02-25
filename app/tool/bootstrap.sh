#!/usr/bin/env bash
# Generate the platform folders (ios/, android/, macos/) that `flutter create`
# would normally produce, then patch in microphone permissions.
#
# The repo deliberately doesn't commit generated platform code: it drifts with
# every Flutter release. This script is idempotent; existing files in lib/,
# test/ and pubspec.yaml are never overwritten by `flutter create`.
set -euo pipefail
cd "$(dirname "$0")/.."

command -v flutter >/dev/null || { echo "flutter not found on PATH: https://docs.flutter.dev/get-started/install" >&2; exit 1; }

flutter create --platforms=ios,android,macos --org dev.ameya690 --project-name readquest .

MIC_TEXT="ReadQuest listens while your child reads aloud so it can help with tricky words. Audio is scored and then discarded."

# iOS + macOS: usage description (required, or the app crashes on first record).
for plist in ios/Runner/Info.plist macos/Runner/Info.plist; do
  [ -f "$plist" ] || continue
  if ! /usr/bin/grep -q NSMicrophoneUsageDescription "$plist"; then
    if command -v plutil >/dev/null; then
      plutil -insert NSMicrophoneUsageDescription -string "$MIC_TEXT" "$plist"
    else
      # Linux CI: insert before the closing </dict>.
      python3 - "$plist" "$MIC_TEXT" <<'PY'
import sys
p, text = sys.argv[1], sys.argv[2]
s = open(p).read()
i = s.rindex("</dict>")
s = s[:i] + f"\t<key>NSMicrophoneUsageDescription</key>\n\t<string>{text}</string>\n" + s[i:]
open(p, "w").write(s)
PY
    fi
    echo "patched $plist"
  fi
done

# macOS sandbox: microphone + outgoing network for the API.
for ent in macos/Runner/DebugProfile.entitlements macos/Runner/Release.entitlements; do
  [ -f "$ent" ] || continue
  python3 - "$ent" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read()
for key in ("com.apple.security.device.audio-input", "com.apple.security.network.client"):
    if key not in s:
        i = s.rindex("</dict>")
        s = s[:i] + f"\t<key>{key}</key>\n\t<true/>\n" + s[i:]
open(p, "w").write(s)
PY
  echo "patched $ent"
done

# Android: RECORD_AUDIO + INTERNET, and allow cleartext to a local dev API.
MANIFEST=android/app/src/main/AndroidManifest.xml
if [ -f "$MANIFEST" ]; then
  python3 - "$MANIFEST" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read()
for perm in ("android.permission.RECORD_AUDIO", "android.permission.INTERNET"):
    tag = f'<uses-permission android:name="{perm}"/>'
    if perm not in s:
        s = s.replace("<application", f"{tag}\n    <application", 1)
if "usesCleartextTraffic" not in s:
    s = s.replace("<application", '<application\n        android:usesCleartextTraffic="true"', 1)
open(p, "w").write(s)
PY
  echo "patched $MANIFEST"
fi

flutter pub get
echo
echo "Done. Start the API (see ../README.md), then:"
echo "  flutter run -d macos --dart-define=API_BASE_URL=http://localhost:8000"
echo "  # Android emulator: --dart-define=API_BASE_URL=http://10.0.2.2:8000"
