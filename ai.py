import math
from config import WIDTH, HEIGHT
from fx import wrapped_delta, wrapped_dist


class AIController:
    def __init__(self, difficulty="PRO"):
        self.difficulty = difficulty

    def decide(self, ai_ship, enemies, asteroids, powerups, bullets, arena_mode):
        alive = [e for e in enemies if e.health > 0]
        if not alive:
            return False, False, 0, False, False, False

        enemy = min(alive, key=lambda e: wrapped_dist(ai_ship.x, ai_ship.y, e.x, e.y, arena_mode))
        dist_enemy = wrapped_dist(ai_ship.x, ai_ship.y, enemy.x, enemy.y, arena_mode)

        target_x, target_y = enemy.x, enemy.y
        lead_scale = 1.0 if self.difficulty == "PRO" else 0.45

        seeking_pu = False
        if powerups and (ai_ship.health < ai_ship.max_hp * 0.55 or ai_ship.shield < 15):
            nearest_pu = min(powerups, key=lambda p: wrapped_dist(ai_ship.x, ai_ship.y, p.x, p.y, arena_mode))
            if wrapped_dist(ai_ship.x, ai_ship.y, nearest_pu.x, nearest_pu.y, arena_mode) < 350:
                target_x, target_y = nearest_pu.x, nearest_pu.y
                seeking_pu = True

        if not seeking_pu:
            t_flight = min(22.0, dist_enemy / 15.0)
            target_x = enemy.x + enemy.vx * t_flight * lead_scale
            target_y = enemy.y + enemy.vy * t_flight * lead_scale

        dx, dy = wrapped_delta(ai_ship.x, ai_ship.y, target_x, target_y, arena_mode)

        avoid_x, avoid_y = 0.0, 0.0
        for ast in asteroids:
            ax, ay = wrapped_delta(ai_ship.x, ai_ship.y, ast.x, ast.y, arena_mode)
            d = math.hypot(ax, ay)
            if 0 < d < ast.radius + 95:
                w = (ast.radius + 95 - d) / 45.0
                avoid_x -= (ax / d) * w
                avoid_y -= (ay / d) * w

        if self.difficulty == "PRO":
            for b in bullets:
                if b["side"] != ai_ship.side:
                    bx, by = wrapped_delta(ai_ship.x, ai_ship.y, b["x"], b["y"], arena_mode)
                    d = math.hypot(bx, by)
                    if 0 < d < 135:
                        avoid_x -= (bx / d) * 1.45
                        avoid_y -= (by / d) * 1.45

        if arena_mode == "cage":
            margin = 95
            if ai_ship.x < margin:
                avoid_x += (margin - ai_ship.x) / 35.0
            elif ai_ship.x > WIDTH - margin:
                avoid_x -= (ai_ship.x - (WIDTH - margin)) / 35.0
            if ai_ship.y < margin + 50:
                avoid_y += (margin + 50 - ai_ship.y) / 35.0
            elif ai_ship.y > HEIGHT - margin:
                avoid_y -= (ai_ship.y - (HEIGHT - margin)) / 35.0

        aim_x = dx + avoid_x * 115
        aim_y = dy + avoid_y * 115
        desired_angle = math.degrees(math.atan2(-aim_y, aim_x)) % 360
        diff = (desired_angle - ai_ship.angle + 180) % 360 - 180

        turn = 1 if diff > 4 else (-1 if diff < -4 else 0)
        thrust = dist_enemy > 175 or seeking_pu or (abs(avoid_x) + abs(avoid_y) > 0.35)
        brake = dist_enemy < 105 and not seeking_pu

        shoot = (not seeking_pu) and abs(diff) < (16 if self.difficulty == "PRO" else 22) and dist_enemy < 760
        use_ability = False
        use_missile = False

        if ai_ship.ability_cd == 0:
            if ai_ship.ability_name in ("EMP Pulse", "Solar Nova") and dist_enemy < 175:
                use_ability = True
            elif ai_ship.ability_name == "Aegis Overcharge" and ai_ship.shield < ai_ship.max_shield * 0.45:
                use_ability = True
            elif ai_ship.ability_name == "Phase Dash" and (dist_enemy > 420 or abs(avoid_x) + abs(avoid_y) > 0.95):
                use_ability = True

        if self.difficulty == "PRO" and ai_ship.missiles > 0 and ai_ship.missile_cd == 0:
            if 180 < dist_enemy < 620 and abs(diff) < 35:
                use_missile = True

        return thrust, brake, turn, shoot, use_ability, use_missile
