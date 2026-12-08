# Build a debug APK on Windows. Fails loudly instead of reporting false success.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$android = Join-Path $root "android"
if (-not (Get-Command java -ErrorAction SilentlyContinue)) { throw "Java (JDK 17) is not installed" }
if (-not $env:ANDROID_HOME) { throw "ANDROID_HOME is not set" }
Push-Location $android
try {
    & .\gradlew.bat --no-daemon clean :app:assembleDebug
    if ($LASTEXITCODE -ne 0) { throw "Gradle reported errors" }
    $apk = Get-ChildItem -Path "app\build\outputs\apk\debug" -Filter *.apk -File | Select-Object -First 1
    if (-not $apk) { throw "No debug APK produced" }
    Write-Host "BUILD OK" -ForegroundColor Green
    Write-Host "APK: $($apk.FullName)"
} finally { Pop-Location }
