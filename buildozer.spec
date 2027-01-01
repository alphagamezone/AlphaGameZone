[app]
title = ALPHA GAME ZONE
package.name = alphagamezone
package.domain = com.alphagamezone
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,ttf,otf
version = 1.0.1
requirements = python3,kivy
orientation = portrait
fullscreen = 0

# Android settings
android.api = 35
android.minapi = 23
android.ndk_api = 23
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
