# ReadQuest app (Flutter)

```bash
./tool/bootstrap.sh     # generates ios/ android/ macos/ and adds microphone permissions
flutter run -d macos --dart-define=API_BASE_URL=http://localhost:8000
flutter test
```

Platform folders aren't committed; `tool/bootstrap.sh` runs `flutter create` for
the installed Flutter version and patches `Info.plist`, the macOS entitlements and
`AndroidManifest.xml`.

Start the API first; see the [root README](../README.md).
