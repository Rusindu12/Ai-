# Android APK — NOVA AI (Flutter)

## Overview
Complete Flutter + Dart Android app, installable APK, NOVA AI logo/icon/splash, sharing the same backend, database, auth, AI Gateway, credits, subscriptions, and payments as the Web app.

## Files
- `mobile/pubspec.yaml` — Flutter project config + dependencies
- `mobile/lib/main.dart` — entry point, theme, routing, providers
- `mobile/lib/theme/app_theme.dart` — light/dark NOVA AI design system
- `mobile/lib/providers/auth_provider.dart`, `theme_provider.dart` — state
- `mobile/lib/services/api_service.dart` — HTTP client to FastAPI backend (`http://10.0.2.2:8000` for emulator)
- `mobile/lib/screens/` — splash, login, register, dashboard, chat, billing, assets, admin, profile, settings
- `mobile/android/` — Android native build (Gradle, Manifest, MainActivity, mipmap icons)
- `mobile/test/widget_test.dart` — widget/unit test
- `.github/workflows/nova-ai-apk.yml` — CI: build, sign, verify, publish APK

## Features
- Registration/login, Google auth
- AI chat + all 16 AI services (image, video, voice, PDF, web search, coding, multi-model, image understanding, summarize, translate, document, TTS, STT, file analysis, research)
- Free & premium models, model selector
- Credits & subscription management, sandbox hosted checkout
- Profile, synced chat history, notifications, settings, dark/light themes
- Phone & tablet responsive, optimized for low/mid-range Android

## Build the APK (GitHub Actions)
Because this sandbox has no Flutter/Android/Java toolchain, the APK is built on GitHub Actions:

1. Push to branch `arena/5159f520-ai` or run `workflow_dispatch`.
2. `.github/workflows/nova-ai-apk.yml`:
   - installs Flutter (stable), JDK 17
   - generates the Gradle wrapper
   - creates a release signing keystore
   - `flutter pub get` + `flutter build apk --release`
   - verifies with `apksigner` + `unzip -l`
   - uploads `NOVA-AI.apk` as a workflow artifact and to the `nova-ai-apk-latest` release
3. Download: `gh run download` → `releases/NOVA-AI.apk`, or from the release.

## Local Flutter build (if you have the toolchain)
```bash
cd mobile
flutter pub get
flutter build apk --release
# Output: build/app/outputs/flutter-apk/app-release.apk
```
Note: set the backend URL in `mobile/lib/services/api_service.dart` (`baseUrl`) to your backend host (emulator uses `10.0.2.2:8000`).

## Security
- Backend URL and API keys are NOT hardcoded secrets — only the public API endpoint.
- No payment or AI credentials in the APK.
- Sandbox payment mode by default.
