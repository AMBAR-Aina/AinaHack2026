# Android: Kotlin, Gradle Kotlin DSL, AGP. One module `app`, package com.ainahack.app.
Runs beside Instagram: detects reels, captures their audio, fact-checks it, shows the verdict over the reel.
- InstagramWatcherService.kt: gets window events from every app, detects the reels viewer by view id, owns the popup.
- ReelPopup.kt: TYPE_ACCESSIBILITY_OVERLAY window over a reel, coloured by the most severe verdict.
- AudioCaptureService.kt: foreground MediaProjection service; ReelAudioRecorder saves 15 s WAV chunks while a reel is on screen.
- FactCheckClient.kt: posts each chunk to the deployed backend's /v1/fact-checks/audio. ReelState.kt links both services.
- MainActivity.kt: opens accessibility settings and asks for microphone and screen capture consent.
- Target: [the live protocol](../docs/LIVE_PROTOCOL.md) replaces reel detection on the phone and chunk POSTs; the popup renders the server's `display` state.
- Versions only in gradle/libs.versions.toml. Build: `./gradlew assembleDebug` (needs JDK 17 and the Android SDK).
