import time, pygame
from pathlib import Path

wj = Path("cloudflare_online/worker.js").read_text(encoding="utf-8")
print("[REPRO 1] _initRoom sends jk:", "jk=" in wj.split("_initRoom")[1].split("}")[0])
print("[REPRO 2] IP rate limit in LobbyDO:", "CF-Connecting-IP" in wj)
print("[REPRO 3] Client sets own RP:", "Number(body.rp" in wj)

nl = Path("net_lan.py").read_text(encoding="utf-8")
print("[REPRO 4] LAN room code auth:", "room_code" in nl)

st = Path("storage.py").read_text(encoding="utf-8")
print("[REPRO 5] Save HMAC tamper check:", "_sig" in st)
print("[REPRO 6] Clock rollback check:", "max_seen_ts" in st)

ui_s = Path("ui.py").read_text(encoding="utf-8")
print("[REPRO 7] ui.py uses top_status:", "top_status" in ui_s)

import main
from storage import load_db, load_settings
from audio import SoundBank
from viewport import Viewport
from touch_controls import TouchControls
from fx import ParallaxStarfield, FXManager
from entities import Spaceship, BossShip
from entities_world import AnimatedAsteroid, PowerUp, ArenaHazards
from match_combat import step_bullets_and_missiles
from match_helpers import get_arena_bg, draw_bullet_fx, draw_match_hud
from camera import draw_tactical_minimap

pygame.init()
scr = pygame.display.set_mode((2400, 1080))
can = pygame.Surface((1280, 720)).convert()
a = main.load_all_assets()
db, stg = load_db(), load_settings()
sfx, vp = SoundBank(muted=True), Viewport(1280, 720, False, True)
vp.handle_resize(2400, 1080)
tc = TouchControls(vp, stg)
fx = FXManager(a["fonts"], a["vfx"], a["ui_icons"])
stars = ParallaxStarfield(1280, 720)
hz = ArenaHazards(a["vfx"], a["ui_icons"])
p1 = Spaceship(a["ships"], 220, 360, "ship_first.png", "left",
               vfx_assets=a["vfx"], proj_assets=a["projectiles"])
boss = BossShip(a["ships"], 5, vfx_assets=a["vfx"], proj_assets=a["projectiles"])
asts = [AnimatedAsteroid(a["ast_large"], a["ast_small"]) for _ in range(3)]
pus = [PowerUp(a["fonts"], ui_icons=a["ui_icons"]) for _ in range(2)]
bul, msl = [], []
t_acc = {"bg": 0.0, "sim": 0.0, "draw": 0.0, "hud": 0.0, "pres": 0.0}

for i in range(120):
    t0 = time.perf_counter()
    can.blit(get_arena_bg(a["bgs"][0][1], (1280, 720)), (0, 0))
    stars.update_and_draw(can, p1.vx * 0.12, p1.vy * 0.12)
    t1 = time.perf_counter()
    p1.move(1.0, False, 0.2, "walls", fx); p1.shoot(bul, fx, sfx, [boss], msl, "walls")
    boss.update_boss([p1], bul, fx, sfx); hz.update([p1, boss], bul, msl, "walls", fx, sfx)
    step_bullets_and_missiles(bul, msl, [p1, boss], asts, a, fx, sfx, db,
                              False, False, None, False, p1, boss, "walls", lambda _: None)
    fx.update()
    t2 = time.perf_counter()
    for x in asts: x.draw(can, "walls", 0, 0)
    for x in pus: x.draw(can, 0, 0)
    for b in bul: draw_bullet_fx(can, b, a["projectiles"], fx.quality == "BATTERY")
    p1.draw(can, "walls", 0, 0); boss.draw(can, "walls", 0, 0); fx.draw(can, 0, 0)
    t3 = time.perf_counter()
    draw_match_hud(can, a["fonts"], p1, boss, "WAVE", 5, 1000, 3, "", "NEBULA", [], 60)
    draw_tactical_minimap(can, p1, [p1], [boss], pus, hz)
    tc.draw(can, a["fonts"], p1, False); fx.draw_low_hp_edge(can, 0.2)
    t4 = time.perf_counter()
    vp.present(scr, can)
    t5 = time.perf_counter()
    t_acc["bg"] += t1 - t0; t_acc["sim"] += t2 - t1; t_acc["draw"] += t3 - t2
    t_acc["hud"] += t4 - t3; t_acc["pres"] += t5 - t4

tot = sum(t_acc.values())
print(f"[PROFILE 120f @2400x1080] total={tot*1000/120:.2f}ms/f (~{120/tot:.1f} FPS)")
for k, v in sorted(t_acc.items(), key=lambda kv: -kv[1]):
    print(f"  {k}: {v*1000/120:.2f}ms ({v*100/tot:.1f}%)")
