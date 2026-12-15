# 🚀 Stellar Arena: Neo-Overdrive Mobile

A fast-paced, neon sci-fi **2D Space Combat, Campaign & Wave Survival** game built for **Android** using **Python, Pygame-CE & Pillow**, featuring multi-touch analog controls, dynamic follow camera, local Wi-Fi/Hotspot LAN multiplayer, Star Shards upgrades, procedural sci-fi audio, and GitHub Actions APK builds.

---

## ✨ Mobile & Gameplay Features

- **Game Modes:**
  - **Quick Play:** Instant `1P vs AI (Pro)` battle
  - **Hangar & Versus:** `1P AI (Normal/Pro)`, `2P Tabletop` (1-Device Split-Touch), `2P LAN Wi-Fi/Hotspot`
  - **Galactic Campaign:** 10 handcrafted Sectors with 3-Star ratings & Boss fights
  - **Wave Survival (Solo & 2P Co-op):** Endless drone waves + **Mothership Boss** every 5 waves
- **Mobile-First Controls:**
  - **Floating / Fixed Virtual Analog Joystick** (auto-throttle & smooth turn)
  - **Classic D-Pad**, **Gyroscope Tilt Steering**, **Auto-Fire**, **Soft Aim-Assist**, & **Bluetooth/OTG Gamepad**
  - **In-Game Drag & Drop Touch HUD Editor** + adjustable button size & Haptic Vibration
- **Camera & Small-Screen Polish:**
  - **Follow Camera** with off-screen target **Radar Arrows** or **Fit** view
  - **3 Graphics Tiers:** `ULTRA`, `HIGH`, and `BATTERY` (30 FPS battery saver)
- **Progression & Economy:**
  - Earn **Star Shards** from matches, waves, asteroids & **Daily Pilot Contracts**
  - Upgrade every warplane's **Hull, Shield, Thrusters & Ability Cooldown** (Lv.1 → Lv.5)
- **Arsenal, Power-Ups & Hazards:**
  - 10 unique Warplanes, Homing Missiles, Orbiting Defense Drones
  - **8 Power-Ups:** `[S]` Shield, `[+]` Repair, `[OD]` Overdrive, `[M]` Missiles, `[D]` Drone, `[T]` Chrono Slow, `[G]` Magnet, `[N]` Nova Nuke
  - **5 Dynamic Hazards:** Black Hole, Linked Wormholes, Ion Nebula, Solar Flare Sweep & Proximity Mines

---

## 📁 Project Structure

```text
StellarArenaProMobile/
├── main.py                  # Mobile game engine, ViewportScaler & lifecycle
├── config.py                # 1280x720 mobile canvas, 1440x860 arena, upgrades & ships
├── platform_android.py      # Android Keep-Screen-On, Haptics & Gyroscope bridge
├── touch_controls.py        # Multi-touch Joystick, D-Pad, Auto-Fire & HUD Editor
├── camera.py                # Smooth Follow/Fit Camera2D & off-screen Radar Arrows
├── progression.py           # Star Shards, Lv.1-5 Ship Upgrades & Daily Missions
├── campaign.py              # 10-Sector Galactic Campaign & Boss definitions
├── net_lan.py               # Zero-internet Local Wi-Fi / Hotspot 2P multiplayer
├── entities.py              # Ships, BossShip, Missiles, Drones, Asteroids & Hazards
├── ai.py                    # Hazard-aware tactical AI controller
├── fx.py                    # Parallax starfield, particles, shockwaves & low-HP pulse
├── audio.py                 # Procedural sci-fi SFX synthesizer
├── assets_loader.py         # TTF font loader, sprite cleaner & 4-deg rotation cache
├── storage.py               # Atomic JSON saves (Android Scoped-Storage safe)
├── paths.py                 # Android app_storage_path & asset resolver
├── ui.py                    # Touch-first Menu, Hangar, Campaign, Lobby & Settings UI
├── buildozer.spec           # Android APK / Play Store AAB build config
└── .github/workflows/
    └── build_apk.yml        # Automated GitHub Actions Android APK builder
📱 Build Android APK / AAB
​Option A: Automated Build via GitHub Actions
​1. Push changes to main branch.
​2. Open GitHub → Actions → Build Android APK.
​3. Download StellarArenaMobile-APK artifact (bin/*.apk) and install on Android.
​Option B: PC Simulation Testing
pip install -r requirements.txt
python main.py
