#!/usr/bin/env bash
# Build a debug APK. Fails loudly instead of reporting a false success.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ANDROID_DIR="$ROOT/android"
fail() { echo "BUILD FAILED: $*" >&2; exit 1; }

command -v java >/dev/null || fail "Java (JDK 17) is not installed"
java -version 2>&1 | grep -Eq '"(17|21)' || echo "WARNING: JDK 17 is the tested version"
[ -n "${ANDROID_HOME:-}" ] || fail "ANDROID_HOME is not set"
[ -d "${ANDROID_HOME}" ] || fail "ANDROID_HOME does not exist: $ANDROID_HOME"
[ -x "$ANDROID_DIR/gradlew" ] || fail "Gradle wrapper missing at android/gradlew"
[ -f "$ANDROID_DIR/settings.gradle.kts" ] || fail "android/settings.gradle.kts missing"

cd "$ANDROID_DIR" || fail "cannot enter android/"
./gradlew --no-daemon clean :app:assembleDebug || fail "Gradle reported errors"

APK="$(find "$ANDROID_DIR/app/build/outputs/apk/debug" -name '*.apk' -type f 2>/dev/null | head -1)"
[ -n "$APK" ] || fail "Gradle finished but no debug APK was produced"
[ -s "$APK" ] || fail "APK file is empty: $APK"
echo "BUILD OK"
echo "APK: $APK"
ls -lh "$APK"
