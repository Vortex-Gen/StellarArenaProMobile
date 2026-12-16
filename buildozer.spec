[app]
title = Stellar Arena: Overdrive
package.name = stellararena
package.domain = com.vortexgen.stellararena
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf,gif,ico,json
version = 1.0.0
requirements = python3,pygame,pillow,pyjnius,android
icon.filename = %(source.dir)s/assets/icon.png
orientation = landscape
fullscreen = 1
android.api = 34
android.minapi = 24
android.ndk = 25b
android.accept_sdk_license = True
android.enable_androidx = True
android.add_src = java_src
android.permissions = INTERNET,ACCESS_NETWORK_STATE,ACCESS_WIFI_STATE,CHANGE_WIFI_MULTICAST_STATE,VIBRATE,WAKE_LOCK
android.gradle_dependencies = com.google.android.gms:play-services-ads:23.0.0
android.meta_data = com.google.android.gms.ads.APPLICATION_ID=ca-app-pub-3940256099942544~3347511713
android.archs = arm64-v8a
android.allow_backup = True
p4a.branch = master

[buildozer]
log_level = 2
warn_on_root = 1
