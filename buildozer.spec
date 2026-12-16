[app]
title = Stellar Arena Mobile
package.name = stellararena
package.domain = com.vortexgen.stellararena
source.dir = .
source.include_exts = py,png,jpg,gif,ttf,ico,json
source.exclude_dirs = tests,bin,.git,__pycache__,dist,build,data
version = 1.0.0
requirements = python3,pygame-ce,pillow,pyjnius
orientation = landscape
fullscreen = 1
icon.filename = %(source.dir)s/assets/icon.png

p4a.branch = develop
p4a.bootstrap = sdl2

android.permissions = VIBRATE,INTERNET,ACCESS_NETWORK_STATE,ACCESS_WIFI_STATE
android.api = 34
android.minapi = 24
android.ndk_api = 24
android.ndk = 25b
android.archs = arm64-v8a,armeabi-v7a
android.skip_update = True
android.accept_sdk_license = True
android.debug_artifact = apk
android.release_artifact = aab

[buildozer]
log_level = 2
warn_on_root = 0
