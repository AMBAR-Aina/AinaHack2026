# Android: Kotlin, Gradle Kotlin DSL, AGP. One module `app`, package com.ainahack.app.
Talks to the server only through [the live protocol](../docs/LIVE_PROTOCOL.md): streams app audio and screenshots, renders the `display` state. No decisions on the phone.
- LiveCaptureService.kt: foreground MediaProjection service; runs AudioStreamer (200 ms PCM) and ScreenshotSampler (400 px JPEG, 1/s).
- LiveConnection.kt: the /v1/live WebSocket (OkHttp): hello, binary frames, display messages, reconnect with backoff.
- VerdictOverlayService.kt: accessibility service that only hosts ReelPopup (TYPE_ACCESSIBILITY_OVERLAY); reads no screen content.
- ReelPopup.kt: shows the last Display exactly; hides after 5 s without one. DisplayBridge.kt links the two services.
- MainActivity.kt: opens accessibility settings and asks for microphone and screen capture consent.
- Never store frames or audio on the phone; never capture the microphone. Read docs/MESSAGES.md "For Android" first.
- Versions only in gradle/libs.versions.toml. Build: `./gradlew assembleDebug` (needs JDK 17 and the Android SDK).
