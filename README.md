# Stellar Arena: Overdrive (Mobile & PC)

Fast-paced 2D arcade space-shooter built with Python and Pygame, engineered for both **Android touchscreens** (via Buildozer / SDL2) and **Desktop (Windows / Linux / macOS)**.

---

## Core Features

- **Multiple Game Modes:**
  - **10-Sector Campaign:** Story progression across 10 sectors featuring unique arena rules, escalating enemy squadrons, and Mothership Boss encounters.
  - **Wave Survival:** Endless waves with boss encounters every 5th wave and an interactive **Perk Draft** system between rounds.
  - **Arcade Duel:** 1v1 tactical dogfights against 4 AI difficulty tiers (`EASY`, `NORMAL`, `HARD`, `INSANE`).
  - **2P Wi-Fi / LAN Multiplayer:** Zero-internet local TCP host/client multiplayer with real-time ship, projectile, asteroid, and power-up sync.
  - **Local 2P Split Controls:** Same-device two-player versus mode on desktop keyboards.
- **Hangar & Progression:**
  - **10+ Unlockable Starships** with distinct stats, primary weapons, and tactical abilities.
  - **Ship Upgrades & Cosmetics:** Upgrade Hull, Shields, Thrusters, Fire Rate, and Missiles, plus equip custom ship skins and engine trails.
  - **Pilot Ranks, Daily Missions & Achievements:** Earn Star Shards and Nova Cores through combat, daily challenges, and milestones.
- **Mobile-First Controls & Display:**
  - **Dynamic / Fixed Virtual Joystick** with dedicated Fire, Skill, Homing Missile, Brake, Auto-Fire toggle, and Pause buttons.
  - **Interactive Touch HUD Editor:** Drag-and-drop button positioning, HUD scale, and opacity controls saved locally.
  - **Aspect-Safe Viewport:** Automatic letterbox scaling from a `1280x720` logical canvas to any phone or monitor resolution, with `FOLLOW` and full `ARENA` camera modes.

---

## Controls

| Action | Android Touch HUD | PC Keyboard (P1) | PC Keyboard (P2) |
| :--- | :--- | :--- | :--- |
| **Thrust / Steer** | Left Virtual Joystick | `W` / `A` / `D` | `Up` / `Left` / `Right` |
| **Brake / Stabilize** | `BRAKE` Button | `S` | `Down` |
| **Primary Fire** | `FIRE` Button or `AUTO:ON` | `Space` | `Enter` |
| **Ship Ability** | `SKILL` Button | `E` / `Left Shift` | `Right Shift` |
| **Homing Missile** | `MSL` Button | `Q` / `F` | `Right Ctrl` |
| **Pause** | `II` Button (Top-Right) | `Esc` / `P` | `Esc` / `P` |

---

## Project Structure

```text
StellarArenaProMobile/
├── main.py                 # Core game loop, combat physics, camera & state router
├── config.py               # Ship stats, arena constants, palettes & achievements
├── entities.py             # Spaceships, BossShip AI, asteroids, missiles & hazards
├── ai.py                   # Tactical AI navigation, evasion & target leading
├── touch_controls.py       # Multi-touch virtual joystick, buttons & HUD layout editor
├── viewport.py             # Resolution-independent logical-to-screen coordinate scaler
├── ui.py                   # Campaign selector, daily missions & pilot records screens
├── ui_menus.py             # Main menu & Hangar ship/upgrade/skin selector
├── ui_settings.py          # Settings, audio sliders & live Touch HUD customizer
├── ui_overlays.py          # LAN lobby, Second-Wind revive & post-match summary modals
├── shop_ui.py              # Star Shard & Nova Core store bundles and crates
├── monetization.py         # Android AdMob bridge wrapper & reward validation
├── net_lan.py              # Non-blocking local TCP LAN host/client session manager
├── progression.py          # Pilot XP levels, ship upgrades & daily mission tracker
├── storage.py              # Persistent JSON save database & settings loader
├── audio.py                # Procedural Web/Chiptune-style SFX & BGM synthesizer
├── fx.py                   # Parallax starfield, particles, shockwaves & screen shake
├── assets_loader.py        # Safe asset & font loader with automatic fallbacks
├── generate_assets.py      # Standalone procedural PNG/GIF generator for ships & icon
├── platform_android.py     # Android wake-lock, immersive fullscreen & haptics
├── java_src/               # Native Android Java bridge for Google Play Services Ads
└── .github/workflows/      # Automated GitHub Actions Android APK build pipeline
### Running Locally (PC / Termux)
1. Install Python 3.10+ and dependencies:
```bash
pip install pygame pillow

2. Generate game sprites, backgrounds, and app icon:
```bash
python generate_assets.py

3. Launch the game:
```bash
python main.py

Building Android APK (GitHub Actions)
Every push to main automatically triggers .github/workflows/build_apk.yml:
1. Generates all required PNG/GIF assets via generate_assets.py.
2. Compiles the Python codebase and java_src/ bridge using Buildozer (Android SDK 34, NDK 25b, SDL2 bootstrap).
3. Publishes the signed debug APK under Actions -> Build Android APK -> Artifacts (StellarArenaOverdrive-APK).
License
Released under the MIT License.
