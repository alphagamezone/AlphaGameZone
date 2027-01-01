[app]
title = ALPHA GAME ZONE
package.name = alphagamezone
package.domain = com.alphagamezone
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,ttf,otf
version = 1.0.2
requirements = python3,kivy
orientation = portrait
fullscreen = 0

# Android settings
android.api = 34
android.minapi = 23
android.ndk_api = 23
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True

# Stable Python-for-Android
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 0
