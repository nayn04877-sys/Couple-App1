#!/usr/bin/env bash
# Report which build toolchains are available. Never claims success it cannot verify.
set -uo pipefail
status=0
echo "== Python =="
if command -v python3 >/dev/null; then
  python3 -c 'import sys;print(sys.version.split()[0]); sys.exit(0 if sys.version_info>=(3,11) else 1)' || status=1
else
  echo "python3 not found"; status=1
fi
echo "== Java (JDK 17 required for Android) =="
if command -v java >/dev/null; then java -version 2>&1 | head -1; else echo "java not found -> Android build unavailable"; status=1; fi
echo "== Android SDK =="
if [ -n "${ANDROID_HOME:-}" ] && [ -d "${ANDROID_HOME}" ]; then
  echo "ANDROID_HOME=$ANDROID_HOME"
  ls "$ANDROID_HOME/platforms" 2>/dev/null | tail -3
else
  echo "ANDROID_HOME not set -> APK build unavailable"; status=1
fi
echo "== Gradle =="
if [ -x android/gradlew ]; then echo "gradle wrapper present"; elif command -v gradle >/dev/null; then gradle --version | head -3; else echo "no Gradle wrapper or binary"; fi
echo "== Node/Bun (tooling only) =="
command -v node >/dev/null && node --version || echo "node not found"
command -v bun >/dev/null && bun --version || echo "bun not found"
exit $status
