# Privacy Policy for Stellar Arena: Overdrive

Effective Date: December 27, 2026

## 1. Local Data Stored on Your Device
All files below stay locally inside the app's private data/cache storage:
- `stellar_database.json`: callsign, match stats, Shards, Nova Cores, XP/level, Rank RP, unlocked/equipped ships, cosmetics, pilots, pets, chips, presets, campaign stars, daily missions, achievements, login streak, VIP status, and reward cooldown/redeem records.
- `stellar_settings.json`: audio settings, graphics/FPS preferences, control bindings, custom touch HUD layout, background index, tutorial flags, ad consent preference, and optional AdMob test device IDs.
- `online_uid.key` and `online_sec.key`: randomly generated device suffix and secret key used solely to authenticate your device with the online lobby.
- `crash.log`: local exception stack traces on crashes (never uploaded automatically).
- `update.apk`: temporary APK file stored in app cache during an in-app update.

## 2. Advertising & Consent (Google AdMob & UMP)
Release builds use Google Mobile Ads SDK (`AdMob`) and Google User Messaging Platform (`UMP`) to gather consent before requesting ads and to serve rewarded/interstitial ads (unless disabled via VIP Pass or build rules). Google may collect/process device identifiers (Android Advertising ID), IP address, and ad interaction/diagnostic signals under Google's Privacy Policy: https://policies.google.com/privacy

## 3. Online Multiplayer, Leaderboard & Voice Chat
- **World Online (`stellararenapromobile.syedmohammedali1412.workers.dev`):** Sends your callsign, equipped ship, rank tier, RP, lobby status, `dev` ID, and SHA-256 hashed `sec` token over HTTPS/WSS for lobby presence, matchmaking, and real-time match/chat relay. Live room state expires shortly after inactivity; Global Top 20 leaderboard entries and hashed auth records persist on Cloudflare Durable Objects.
- **Voice Chat (`RECORD_AUDIO`):** When mic is unmuted in LAN/Online squads, live u-law audio frames stream in real time to active squadmates (over local TCP on LAN or relayed via Room WebSocket online). Audio is never recorded or stored on any server.

## 4. Ad Guard & In-App Updater (`stellar-guard` & GitHub)
- `network_guard.py` sends a SHA-256 hash of Android ID/hostname and network transport type (`wifi`/`mobile`) to `stellar-guard.syedmohammedali1412.workers.dev` in debug/owner-configured checks.
- Non-Play-Store builds query `/version` and download signed APKs from GitHub Releases (`github.com/Vortex-Gen/StellarArenaProMobile`), verified by SHA-256 and signing certificate.

## 5. Local Wi-Fi / LAN Multiplayer
4P LAN mode uses local UDP broadcast discovery and direct TCP sockets on your local Wi-Fi network.

## 6. Contact
Issues/inquiries: https://github.com/Vortex-Gen/StellarArenaProMobile/issues
