# Privacy Policy for Stellar Arena: Overdrive

Effective Date: December 25, 2026

## 1. Local Game Data
Gameplay progress (scores, unlocked ships, upgrades, missions, achievements), audio preferences, touch HUD layout, and ad consent choice stay locally on your device as JSON files. Crash diagnostics (`crash.log`) are stored only on your device.

## 2. Advertising (Google AdMob)
Production release builds display rewarded and interstitial ads via Google AdMob. Depending on your region and consent selection in **Settings -> AD PREFERENCES**, Google may process device identifiers (Android Advertising ID), IP address, and ad interaction data under Google's Privacy Policy:
https://policies.google.com/privacy

## 3. Online Multiplayer, Matchmaking & Voice Chat
When using **World Online / Quick Match**, the game sends your chosen callsign, equipped ship, rank tier, and a hashed device identifier (`SHA-256`) over HTTPS/WSS to our Cloudflare Durable Objects relay solely for real-time lobby presence, matchmaking, and match state synchronization. Ephemeral lobby/room state expires automatically within 15-20 seconds of inactivity.

When you enable **Microphone (`RECORD_AUDIO`)** in LAN or Online Squads, live compressed voice frames are streamed peer-to-peer/relayed in real time only to active squadmates while mic is unmuted. Voice audio is never recorded, stored, or analyzed on any server.

## 4. Local Wi-Fi / LAN Multiplayer
4P LAN mode uses local UDP broadcast discovery and direct TCP sockets between devices on your local network.

## 5. Children's Privacy & Contact
The game does not knowingly collect personal emails, phone numbers, or precise GPS location.
Contact: https://github.com/Vortex-Gen/StellarArenaProMobile/issues
