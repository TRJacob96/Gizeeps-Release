#!/usr/bin/env bash
# Build Geeps-2.32.0.apk from live87-blaze.apk
# Requirements: Python 3.11+, Java (keytool), zipalign + apksigner on PATH
# Run: bash build.sh /path/to/live87-blaze.apk
set -e
APK="${1:?Usage: bash build.sh /path/to/live87-blaze.apk}"
python3 -m venv .venv
.venv/bin/pip install -q -r requirements-buddy-apk.txt
.venv/bin/python configure_buddy_apk.py \
  --apk "$APK" \
  --server "https://yeeps-buddy-apk-gizeeps.onrender.com" \
  --photon-app-id "3a74b2c4-fc73-4864-a85c-547cc67c8817" \
  --photon-voice-app-id "b139ac76-ae38-4b31-bc55-8a2427fbfcd0" \
  --out "Geeps-2.32.0.apk"
echo ""
echo "Done: Geeps-2.32.0.apk"
echo "Back up .keys/yeeps-buddy.keystore and .keys/yeeps-buddy.keystore.pass"
