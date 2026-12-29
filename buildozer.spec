[app]
title = Stellar Arena: Overdrive
package.name = stellararena
package.domain = com.vortexgen
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf,gif,json,webp,ogg,wav
source.exclude_dirs = tests,bin,.git,.github,__pycache__,cloudflare_worker,cloudflare_online,tools,.backups
source.exclude_patterns = assets/raw_sheets/*,assets/_backup_raw/*,.backup_part1/*,generate_assets.py,upgrade_*.sh,hotfix_*.sh
version = 1.0.0
android.numeric_version = 1
requirements = python3==3.11.9,hostpython3==3.11.9,pygame==2.6.1,pillow,pyjnius,android,certifi
icon.filename = %(source.dir)s/assets/icon.png
presplash.filename = %(source.dir)s/assets/splash.png
android.presplash_color = #060A16
orientation = landscape
fullscreen = 1
android.api = 36
android.minapi = 26
android.ndk = 28c
android.accept_sdk_license = True
android.enable_androidx = True
android.add_src = java_src
android.permissions = INTERNET,ACCESS_NETWORK_STATE,ACCESS_WIFI_STATE,CHANGE_WIFI_MULTICAST_STATE,VIBRATE,RECORD_AUDIO,MODIFY_AUDIO_SETTINGS,WAKE_LOCK,REQUEST_INSTALL_PACKAGES
android.gradle_dependencies = com.google.android.gms:play-services-ads:23.0.0,com.google.android.ump:user-messaging-platform:2.2.0
android.meta_data = com.google.android.gms.ads.APPLICATION_ID=ca-app-pub-7293846721000268~9196581044
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = True
p4a.branch = develop
[buildozer]
log_level = 2
warn_on_root = 1
android.release_artifact = aab
android.debug_artifact = apk
p4a.bootstrap = sdl2
