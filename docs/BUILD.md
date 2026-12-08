# Build & Run

## Backend

```bash
./scripts/install.sh
cd backend && .venv/bin/python -m alembic upgrade head
./scripts/run.sh                     # 0.0.0.0:8000
```

Docker:

```bash
cd backend
docker build -t forgelab-api .
docker run -p 8000:8000 -e SECRET_KEY=... -e DATABASE_URL=postgresql+psycopg://... forgelab-api
```

Tests: `cd backend && .venv/bin/pytest tests -q --junitxml=test-results/junit.xml`

## Android

Requirements: JDK 17, Android SDK 35, `ANDROID_HOME` set.

```bash
cd android
./gradlew :app:assembleDebug -PFORGELAB_API_BASE_URL=https://api.example.com/
./gradlew :app:assembleRelease   # requires signing config
```

Or `./scripts/build-apk.sh`, which validates Java, SDK, wrapper and the produced APK and exits non-zero on failure.

Release signing (keystore never committed):

```kotlin
signingConfigs { create("release") { storeFile = file(System.getenv("KEYSTORE_PATH")!!); storePassword = System.getenv("KEYSTORE_PASSWORD"); keyAlias = System.getenv("KEY_ALIAS"); keyPassword = System.getenv("KEY_PASSWORD") } }
```

### Current environment note

This workspace has no JDK and no Android SDK, so no APK has been built or verified here. The Android source is also only partially generated (theme, components, application entry); data layer, DI, navigation and screens are incomplete.
