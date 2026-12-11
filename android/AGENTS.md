# Android: Kotlin, Gradle Kotlin DSL, AGP. One module `app`, package com.ainahack.app.
Runs beside Instagram through an accessibility service and draws a popup over Instagram reels.
- InstagramWatcherService.kt: gets window events from every app (to see Instagram open and close), detects the reels viewer by view id.
- ReelPopup.kt: the TYPE_ACCESSIBILITY_OVERLAY window shown over a reel; needs no extra permission.
- MainActivity.kt: the launcher screen; sends the user to accessibility settings to enable the service.
- Versions only in gradle/libs.versions.toml. Build: `./gradlew assembleDebug` (needs JDK 17 and the Android SDK).
