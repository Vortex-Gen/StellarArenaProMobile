#!/usr/bin/env bash
set -euo pipefail
[ -f main.py ] && [ -f config.py ] || { echo "Run from repo root"; exit 1; }
B=".backups/deep_upgrade_$(date +%Y%m%d_%H%M%S)_$$"
F="ai.py net_online.py net_lan.py match_combat.py shop_ui.py"
mkdir -p "$B"; cp $F "$B/"
trap 'cp "$B"/*.py .; echo "FAIL: restored from $B"' ERR
python3 - <<'PY'
E = []
def e(f, old, new, n=1):
    E.append((f, old, new, n))
e("ai.py", 'if not ship or not target or ship.health <= 0 or target.health <= 0 or getattr(target, "downed_timer", 0) > 0:\n        return\n', 'if not ship or ship.health <= 0:\n        return\n    if not target or target.health <= 0 or getattr(target, "downed_timer", 0) > 0:\n        ship.move(0, False, 0, arena_mode, fx)\n        return\n')
e("ai.py", 'for b in bullets[:14]:\n        if b.get("side") == ship.side: continue\n', 'for b in sorted((x for x in bullets if x.get("side") != ship.side), key=lambda x: wrapped_dist(ship.x, ship.y, x["x"], x["y"], arena_mode))[:14]:\n')
e("ai.py", 'else 0.16) * cfg["spd_sc"]\n    ship.move(thrust, (dist < prof["min_dist"] * 0.72 and abs(aim_diff) < 24.0), turn, arena_mode, fx)\n', 'else 0.5) * cfg["spd_sc"]\n    ship._stuck = getattr(ship, "_stuck", 0) + 1 if math.hypot(ship.vx, ship.vy) < 0.6 else 0\n    if ship._stuck > 25:\n        ship._stuck, ship._escape = 0, 20\n    if getattr(ship, "_escape", 0) > 0:\n        ship._escape -= 1\n        home = math.degrees(math.atan2(ship.y - ARENA_H / 2, ARENA_W / 2 - ship.x))\n        turn, thrust = max(-1.0, min(1.0, ((home - ship.angle + 180) % 360 - 180) / 30.0)), 1.0\n    ship.move(thrust, False, turn, arena_mode, fx)\n')
e("net_online.py", 'fast = self._fast_poll or bool', 'fast = self._fast_poll or self.mm_waiting or bool')
e("net_online.py", 'self.my_slot = int(msg.get("slot", 2))\n', 'old_slot, self.my_slot = self.my_slot, int(msg.get("slot", 2))\n            if old_slot != self.my_slot:\n                self.slots_meta.pop(old_slot, None)\n            if self._my_meta:\n                self.slots_meta[self.my_slot] = dict(self._my_meta)\n')
e("net_online.py", '            self.rematch_slots.discard(sl)\n            if self.role == "host":', '            self.rematch_slots.discard(sl)\n            if self.role == "client" and sl == 1:\n                self._meta_sent = self._host_confirmed_me = False\n            if self.role == "host":')
e("net_lan.py", 'self._rx_buf, self._tx_buf, self._events, self._pings, self._audio, self._chats = "",', 'self._rx_buf, self._tx_buf, self._events, self._pings, self._audio, self._chats = b"",')
e("net_lan.py", 'self._tx_buf, self._rx_buf = True, "IDLE", b"", ""', 'self._tx_buf, self._rx_buf = True, "IDLE", b"", b""')
e("net_lan.py", 'buf = self._client_rx.get(slot, "") + chunk.decode("utf-8", errors="ignore")', 'buf = self._client_rx.get(slot, b"") + chunk')
e("net_lan.py", 'while "\\n" in buf:\n', 'while b"\\n" in buf:\n')
e("net_lan.py", 'ln, buf = buf.split("\\n", 1)', 'ln, buf = buf.split(b"\\n", 1)')
e("net_lan.py", 'json.loads(ln))\n                                except json.JSONDecodeError', 'json.loads(ln.decode("utf-8", "replace")))\n                                except json.JSONDecodeError')
e("net_lan.py", 'self._rx_buf += chunk.decode("utf-8", errors="ignore")\n', 'self._rx_buf += chunk\n')
e("net_lan.py", 'while "\\n" in self._rx_buf:', 'while b"\\n" in self._rx_buf:')
e("net_lan.py", 'self._rx_buf.split("\\n", 1)', 'self._rx_buf.split(b"\\n", 1)')
e("net_lan.py", 'self._handle_client_msg(json.loads(ln))', 'self._handle_client_msg(json.loads(ln.decode("utf-8", "replace")))')
e("net_lan.py", 'self._client_rx[slot], self._client_tx[slot], self.connected = cs, "",', 'self._client_rx[slot], self._client_tx[slot], self.connected = cs, b"",')
e("match_combat.py", '-b["vx"], -b["vy"], GREEN\n', '-b["vx"], -b["vy"], GREEN\n                    b["owner"], b["angle"], b["life"] = shp, (b.get("angle", 0.0) + 180) % 360, 54\n')
e("shop_ui.py", 'def _finish_spin(mode_sp):', 'def _finish_spin(mode_sp, rolled=None):')
e("shop_ui.py", 'ok, bt, bi, bc = open_supply_crate(db, "cyber", free_ad=True) if mode_sp', 'ok, bt, bi, bc = rolled if rolled else open_supply_crate(db, "cyber", free_ad=True) if mode_sp')
e("shop_ui.py", 'db["last_free_spin_ts"] = time.time(); spin_vel, spin_cb = 0.65, (lambda: _finish_spin("cyber_done"))', 'db["last_free_spin_ts"] = time.time(); res = open_supply_crate(db, "cyber", free_ad=True); spin_vel, spin_cb = 0.65, (lambda r=res: _finish_spin("cyber_done", r))')
e("shop_ui.py", 'else: db["gems"] -= 15; spin_vel, spin_cb = 0.65, (lambda: _finish_spin("cyber_done"))', 'else: db["gems"] -= 15; res = open_supply_crate(db, "cyber", free_ad=True); spin_vel, spin_cb = 0.65, (lambda r=res: _finish_spin("cyber_done", r))')
out = {}
for f, old, new, n in E:
    s = out.get(f) or open(f, encoding="utf-8").read()
    if new not in s:
        c = s.count(old)
        assert c == n, f"{f}: anchor count {c} != {n}: {old[:60]!r}"
        s = s.replace(old, new)
    out[f] = s
for f, s in out.items():
    compile(s, f, "exec")
for f, s in out.items():
    open(f, "w", encoding="utf-8").write(s)
PY
python3 -m py_compile *.py
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 - <<'PY'
import sys, types
import ai, net_online, net_lan
fails = []
def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    ok or fails.append(name)
class Ship:
    def __init__(s, x, side):
        s.x, s.y, s.vx, s.vy, s.angle, s.side = x, 300.0, 0.0, 0.0, 0.0, side
        s.health, s.max_hp, s.radius, s.downed_timer, s.missiles, s.moves = 100, 100, 20, 0, 0, []
    def move(s, *a): s.moves.append(a)
    def shoot(s, *a): pass
    def activate_ability(s, *a, **k): pass
a, t = Ship(60.0, "right"), Ship(700.0, "left")
for _ in range(60):
    ai.update_ai_ship(a, t, [], [], [], [], "walls", "EASY", None, None)
check("AI stuck breakout thrust", any(m[0] == 1.0 for m in a.moves))
t.health = 0
n = len(a.moves)
ai.update_ai_ship(a, t, [], [], [], [], "walls", "EASY", None, None)
check("AI still ticks on dead target", len(a.moves) == n + 1)
S = net_online.OnlineSession
s = S.__new__(S)
s.my_slot, s.slots_meta, s._my_meta, s._host_confirmed_me = 2, {2: {"n": "me"}}, {"n": "me"}, True
s.lan_mode, s.arena_mode = "COOP_WAVE", "walls"
s._handle_client_msg({"type": "assign", "slot": 3})
check("assign migrates slots_meta", list(s.slots_meta) == [3])
L = net_lan.LanSession if hasattr(net_lan, "LanSession") else None
src = open("net_lan.py", encoding="utf-8").read()
check("LAN buffers raw bytes (source check)", 'errors="ignore")\n                        if len' not in src and "self._rx_buf += chunk\n" in src)
src = open("match_combat.py", encoding="utf-8").read()
check("reflect swaps owner (source check)", 'b["owner"], b["angle"], b["life"] = shp' in src)
sys.exit(1 if fails else 0)
PY
trap - ERR
echo "DONE. Rollback: cp $B/*.py ."
