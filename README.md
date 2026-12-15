# 🚀 Stellar Arena: Neo-Overdrive Pro

A fast-paced, neon sci-fi **2D Space Combat & Wave Survival** game built with **Python, Pygame & Pillow**, featuring smart background-cleaned sprites, 2x supersampled rotation, procedural sci-fi audio, tactical AI, boss battles, arena hazards, and full in-game keybind customization.

---

## ✨ Key Features

- **5 Game Modes:**
  - **Quick Play:** Instant `1P vs AI (Pro)` launch
  - **1P vs AI (Normal / Pro):** Lead-target aiming, asteroid/bullet dodging, smart pickups & abilities
  - **2P Local Versus:** Competitive Best-of-1, Best-of-3, or Best-of-5 rounds
  - **Wave Survival (Solo & 2P Co-op):** Endless AI drone waves + **Mothership Boss** every 5 waves
- **10 Playable Warplanes:** Unique HP, Shield, Speed, Weapon Types, and Special Abilities
- **Tactical Arsenal:** Homing Missiles, Orbiting Defense Drones, Air-Brake turns, and Ramming Physics
- **2 Arena Types & Dynamic Hazards:** **Warp** (seamless edge wrapping) or **Cage** (bouncing walls), plus Black Hole, Linked Wormholes & Ion Nebula
- **Procedural Audio Engine:** 14 anti-clipped synthesized sci-fi SFX (zero external `.wav` files needed)
- **Career Database & Achievements:** Auto-saved stats, win streaks, ship win counts, and 7 achievements

---

## 📖 Complete Pilot Field Manual (Default Guide)

### 🎮 Default Controls (Remappable In-Game via *Manual & Keybinds*)

| Action | Player 1 | Player 2 |
| :--- | :---: | :---: |
| **Thrust (Forward)** | `W` | `↑` (Up) |
| **Air-Brake / Reverse** | `S` | `↓` (Down) |
| **Turn Left / Right** | `A` / `D` | `←` / `→` |
| **Primary Weapon** | `SPACE` | `ENTER` |
| **Special Ability (4s CD)** | `E` | `/` |
| **Homing Missile** | `Q` | `.` |

**Menu & Global Shortcuts:**
- **Hangar:** `WASD` / Left-Click (P1) • `Arrows` / Right-Click (P2/AI) • `TAB` Map • `V` Mode • `B` Arena (`Warp/Cage`) • `ENTER` Launch
- **In-Game / Menus:** `ESC` Pause / Back • `M` Mute Audio • `F11` Fullscreen • `R` Rematch • `S` Hangar

---

### ⚔️ Combat, Weapons & Abilities

- **Shields & Hull:** Shields absorb hits first and slowly regenerate (unless jammed by EMP).
- **Air-Brake & Ramming:** Brake tightens turns & dodges missiles. High-speed collisions deal ram damage.
- **Asteroids:** Large asteroids split into 2 fast mini-asteroids and drop Power-Ups.
- **Weapons:**
  - `TWIN`: Dual parallel plasma bolts (balanced DPS & accuracy)
  - `RAPID`: High fire-rate micro-bolts (aggressive close dogfighting)
  - `SPREAD`: 3-way fan shot (shreds close targets & asteroids)
  - `SINGLE_HEAVY`: High-damage heavy plasma orb
  - `HOMING MISSILE`: Start with 2 (max 4); locks onto nearest target & curves toward it
- **Special Abilities (4-Second Cooldown):**
  - `Phase Dash`: High-speed invulnerable blink leaving ghost afterimages
  - `EMP Pulse`: Clears enemy bullets, knocks back & jams enemy thrust/shield regen
  - `Aegis Overcharge`: Restores +40 Shield & +14 HP + reflects enemy bullets for 2s
  - `Solar Nova`: Fires a 12-way 360° burst of solar plasma orbs

---

### 🎁 Power-Ups, Arena Hazards & Achievements

- **Power-Ups:** `[S]` Shield (+35) • `[+]` Repair (+28 HP) • `[OD]` Overdrive (Speed + Fire-Rate + DMG) • `[M]` +2 Missiles • `[D]` Defense Drone (Orbits & auto-fires for 12s)
- **Arena Hazards (Toggleable):**
  - **Black Hole:** Gravity well near center that pulls ships, bullets & missiles
  - **Wormholes:** Linked Cyan & Orange portals that teleport ships across the map
  - **Ion Nebula:** Glowing green zone that rapidly recharges shields & cools abilities
- **Achievements:** `FIRST BLOOD` (Win 1st match) • `UNTOUCHABLE` (Win round at 100% HP) • `NO U!` (Reflect a bullet) • `LOCK & LOAD` (Missile hit) • `ACE PILOT` (3-win streak) • `ASTEROID BREAKER` (Destroy 10 asteroids) • `BOSS SLAYER` (Defeat Wave 5 Mothership Boss)

---

### 🚀 Warplane Fleet Roster

| Ship | HP | Shield | Speed | Weapon | Ability |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Valkyrie Prime** | 115 | 65 | 68 | Twin | EMP Pulse |
| **Apex Orion** | 125 | 75 | 62 | Heavy | Aegis Overcharge |
| **Neon Striker** | 95 | 55 | 84 | Rapid | Phase Dash |
| **Solar Phantom** | 110 | 60 | 72 | Spread | Solar Nova |
| **Cyber Phantom** | 100 | 55 | 79 | Twin | Phase Dash |
| **Inferno Hawk** | 115 | 55 | 74 | Spread | Solar Nova |
| **Hyperion Star** | 105 | 70 | 75 | Rapid | EMP Pulse |
| **Aegis Leviathan** | 145 | 90 | 56 | Heavy | Aegis Overcharge |
| **Quantum Dreadnought** | 135 | 85 | 60 | Spread | EMP Pulse |
| **Shadow Reaper** | 110 | 65 | 78 | Rapid | Phase Dash |

---

## 📁 Project Structure

```text
StellarArenaPro/
├── main.py                  # Game loop, Versus & Wave Survival engine
├── config.py                # Colors, ship stats, achievements, default keybinds
├── paths.py                 # Source & PyInstaller (.exe) safe path resolver
├── storage.py               # JSON save/load for career stats & settings
├── audio.py                 # Procedural sci-fi sound synthesizer
├── assets_loader.py         # PIL flood-fill cleaner & 2x supersampled sprite loader
├── fx.py                    # Parallax stars, particles, shockwaves, achievement toasts
├── entities.py              # Ships, BossShip, Missiles, Drones, Asteroids, Hazards
├── ai.py                    # Wrapped-aware tactical AI controller
├── ui.py                    # Menu, Hangar, Manual+Keybinder, Stats, Settings, HUD
├── build_exe.py             # Standalone Windows .exe builder (PyInstaller)
├── run_game.bat             # Windows double-click game launcher
├── requirements.txt         # Python dependencies
├── README.md                # Documentation & Pilot Manual
├── LICENSE                  # MIT License
├── .gitignore               # Git ignore rules
├── assets/
│   ├── icon.ico             # App & executable icon (256x256 .ico)
│   ├── backgrounds/         # background.png, background9.png
│   ├── ships/               # 10 ship PNG sprites
│   └── gifs/                # astroid.gif
└── data/                    # Auto-created JSON saves (gitignored)
