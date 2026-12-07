# Geeps APK Builder

Builds **Geeps 2.32.0** (`com.GizmoGames.Geeps`) from the original `live87-blaze.apk`.

## Requirements

- Python 3.11+
- Java (for `keytool`) — JDK 11+ works
- Android Build-Tools: `zipalign` and `apksigner` on PATH
  - macOS: `brew install android-platform-tools` then install Build-Tools via Android Studio
  - Linux: `apt install apksigner zipalign`
  - Windows: install Android Studio → SDK Manager → Build-Tools 34+

## Build

```bash
bash build.sh /path/to/live87-blaze.apk
```

Outputs `Geeps-2.32.0.apk`. First run creates `.keys/yeeps-buddy.keystore` — back it up.

## Install on Quest

```bash
adb install -r Geeps-2.32.0.apk
```

Or use SideQuest.

## Server

`https://yeeps-buddy-apk-gizeeps.onrender.com`

Configure Photon Realtime Custom Authentication URL to that address (trailing slash).
Allow anonymous clients on both Realtime and Voice apps.
