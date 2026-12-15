"""DOM: ເກມຈຳລອງ FPS ມຸມເທິງ (ເພື່ອສາທິດ Wallhack ແລະ Aimbot ຈຳລອງ ໃນເກມຂອງຕົວເອງເທົ່ານັ້ນ)

ແລ່ນແຍກກັນ:
  - python dom.py     -> ເປີດເກມປົກກະຕິ (cheat ຖືກລັອກ)
  - python loader.py  -> ເປີດ Loader ເພື່ອ login ແລ້ວເປີດເກມພ້ອມ Wallhack / Aimbot ຈຳລອງ
"""
import ctypes
import math
import os
import random
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path

W, H = 960, 620
PLAYER_R, ENEMY_R = 11, 13
PLAYER_SPEED, ENEMY_SPEED = 190.0, 70.0
FIRE_COOLDOWN, DAMAGE = 0.22, 34
AIM_FOV, AIM_SMOOTH = 170, 11.0
ENEMY_COUNT = 6

# ກຳແພງ: (x, y, ກວ້າງ, ສູງ)
_BORDER = [(0, 0, W, 12), (0, H - 12, W, 12), (0, 0, 12, H), (W - 12, 0, 12, H)]
_INNER = [
    (180, 110, 26, 190), (180, 380, 26, 140), (360, 60, 220, 26),
    (330, 250, 26, 200), (520, 200, 200, 26), (520, 420, 26, 150),
    (700, 90, 26, 200), (700, 380, 180, 26), (450, 520, 180, 26),
]
WALLS = [(x, y, x + w, y + h) for x, y, w, h in _BORDER + _INNER]

BG, GRID, WALL, WALL_EDGE = "#0b0b12", "#14141f", "#232338", "#3b3b5c"
PLAYER, ENEMY = "#3b82f6", "#ef4444"
ESP_VISIBLE, ESP_HIDDEN = "#ff4d4d", "#ffd400"
ACCENT, CYAN, TEXT, MUTED = "#a855f7", "#22d3ee", "#ecebff", "#8b8aa8"
OK, OFF = "#3ddc97", "#ff5d73"
FONT_FAMILIES = ("Noto Sans Lao", "Leelawadee UI", "Lao UI", "Tahoma")


# ---------- ຟອນ ----------
def register_fonts():
    font_dir = os.environ.get("DOM_FONT_DIR") or str(Path(__file__).parent / "fonts")
    if not sys.platform.startswith("win") or not os.path.isdir(font_dir):
        return
    for font_file in Path(font_dir).glob("*.ttf"):
        try:
            ctypes.windll.gdi32.AddFontResourceExW(str(font_file), 0x10, 0)
        except (AttributeError, OSError):
            pass


def pick_family(root):
    available = set(tkfont.families(root))
    return next((n for n in FONT_FAMILIES if n in available), "TkDefaultFont")


# ---------- ຄະນິດສາດ / ການຕຳກັນ ----------
def circle_hits_rect(x, y, r, rect):
    x1, y1, x2, y2 = rect
    cx, cy = min(max(x, x1), x2), min(max(y, y1), y2)
    return (x - cx) ** 2 + (y - cy) ** 2 < r * r


def blocked(x, y, r):
    return any(circle_hits_rect(x, y, r, wall) for wall in WALLS)


def ray_rect(ox, oy, dx, dy, rect):
    """ໄລຍະ t ທີ່ລັງສີຊົນສີ່ຫຼ່ຽມ (ຫຼື None)"""
    x1, y1, x2, y2 = rect
    tmin, tmax = 0.0, float("inf")
    for o, d, lo, hi in ((ox, dx, x1, x2), (oy, dy, y1, y2)):
        if abs(d) < 1e-9:
            if o < lo or o > hi:
                return None
        else:
            t1, t2 = (lo - o) / d, (hi - o) / d
            if t1 > t2:
                t1, t2 = t2, t1
            tmin, tmax = max(tmin, t1), min(tmax, t2)
            if tmin > tmax:
                return None
    return tmin


def ray_circle(ox, oy, dx, dy, cx, cy, r):
    fx, fy = ox - cx, oy - cy
    b = fx * dx + fy * dy
    disc = b * b - (fx * fx + fy * fy - r * r)
    if disc < 0:
        return None
    t = -b - math.sqrt(disc)
    return t if t >= 0 else None


def first_wall_t(ox, oy, dx, dy):
    hits = [t for t in (ray_rect(ox, oy, dx, dy, w) for w in WALLS) if t is not None]
    return min(hits) if hits else float("inf")


def has_line_of_sight(ax, ay, bx, by):
    dist = math.hypot(bx - ax, by - ay)
    if dist < 1e-6:
        return True
    return first_wall_t(ax, ay, (bx - ax) / dist, (by - ay) / dist) >= dist


# ---------- ບອດສັດຕູ ----------
class Bot:
    def __init__(self, number, avoid):
        self.name = f"BOT-{number}"
        self.respawn(avoid)

    def respawn(self, avoid):
        while True:
            x, y = random.uniform(40, W - 40), random.uniform(40, H - 40)
            if not blocked(x, y, ENEMY_R + 6) and math.hypot(x - avoid[0], y - avoid[1]) > 220:
                break
        self.x, self.y, self.hp = x, y, 100
        self.angle = random.uniform(0, math.tau)
        self.timer = random.uniform(0.8, 2.0)

    def update(self, dt):
        self.timer -= dt
        if self.timer <= 0:
            self.angle = random.uniform(0, math.tau)
            self.timer = random.uniform(0.8, 2.0)
        step = ENEMY_SPEED * dt
        nx = self.x + math.cos(self.angle) * step
        ny = self.y + math.sin(self.angle) * step
        moved = False
        if not blocked(nx, self.y, ENEMY_R):
            self.x, moved = nx, True
        if not blocked(self.x, ny, ENEMY_R):
            self.y, moved = ny, True
        if not moved:
            self.timer = 0


# ---------- ເກມ ----------
class DomGame:
    def __init__(self, root):
        self.root = root
        register_fonts()
        self.family = pick_family(root)
        # cheat ໃຊ້ໄດ້ສະເພາະເມື່ອເກມຖືກເປີດຜ່ານ Loader (login ຜ່ານແລ້ວ)
        self.unlocked = os.environ.get("DOM_LICENSED") == "1"
        cheats = {c.strip() for c in os.environ.get("DOM_CHEATS", "").split(",")}
        self.wallhack = self.unlocked and "wallhack" in cheats
        self.aimbot = self.unlocked and "aimbot" in cheats

        root.title("DOM")
        root.configure(bg=BG)
        root.resizable(False, False)
        self.canvas = tk.Canvas(root, width=W, height=H, bg=BG, highlightthickness=0,
                                cursor="none")
        self.canvas.pack()
        self.draw_static()

        self.px, self.py = 90.0, H / 2
        self.aim = [W / 2.0, H / 2.0]
        self.keys, self.firing = set(), False
        self.kills, self.shots, self.next_fire = 0, 0, 0.0
        self.tracers, self.flash = [], 0.0
        self.bots = [Bot(i + 1, (self.px, self.py)) for i in range(ENEMY_COUNT)]

        root.bind("<KeyPress>", self.on_key_down)
        root.bind("<KeyRelease>", lambda e: self.keys.discard(e.keysym.lower()))
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<B1-Motion>", self.on_motion)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<ButtonRelease-1>", lambda e: setattr(self, "firing", False))
        self.canvas.focus_set()
        self.last = time.time()
        self.tick()

    # ----- ການຄວບຄຸມ -----
    def on_key_down(self, event):
        key = event.keysym.lower()
        self.keys.add(key)
        if key == "f1" and self.unlocked:
            self.wallhack = not self.wallhack
        elif key == "f2" and self.unlocked:
            self.aimbot = not self.aimbot
        elif key == "escape":
            self.root.destroy()

    def on_motion(self, event):
        self.aim = [float(event.x), float(event.y)]

    def on_press(self, event):
        self.firing = True
        self.aim = [float(event.x), float(event.y)]

    # ----- ເຫດຜົນເກມ -----
    def move_player(self, dt):
        dx = (("d" in self.keys) or ("right" in self.keys)) - (("a" in self.keys) or ("left" in self.keys))
        dy = (("s" in self.keys) or ("down" in self.keys)) - (("w" in self.keys) or ("up" in self.keys))
        if dx and dy:
            dx, dy = dx * 0.7071, dy * 0.7071
        nx, ny = self.px + dx * PLAYER_SPEED * dt, self.py + dy * PLAYER_SPEED * dt
        if not blocked(nx, self.py, PLAYER_R):
            self.px = nx
        if not blocked(self.px, ny, PLAYER_R):
            self.py = ny

    def find_aim_target(self):
        """Aimbot: ເລືອກສັດຕູທີ່ເຫັນໄດ້ ແລະຢູ່ໃກ້ເປົ້າເລັງທີ່ສຸດພາຍໃນວົງ FOV"""
        best, best_d = None, AIM_FOV
        for bot in self.bots:
            d = math.hypot(bot.x - self.aim[0], bot.y - self.aim[1])
            if d < best_d and has_line_of_sight(self.px, self.py, bot.x, bot.y):
                best, best_d = bot, d
        return best

    def shoot(self, now):
        self.shots += 1
        self.next_fire = now + FIRE_COOLDOWN
        ang = math.atan2(self.aim[1] - self.py, self.aim[0] - self.px)
        dx, dy = math.cos(ang), math.sin(ang)
        wall_t = first_wall_t(self.px, self.py, dx, dy)
        hit, hit_t = None, wall_t
        for bot in self.bots:
            t = ray_circle(self.px, self.py, dx, dy, bot.x, bot.y, ENEMY_R)
            if t is not None and t < hit_t:
                hit, hit_t = bot, t
        end_t = min(hit_t, 1400)
        self.tracers.append((self.px, self.py, self.px + dx * end_t,
                             self.py + dy * end_t, now + 0.08))
        if hit:
            hit.hp -= DAMAGE
            self.flash = now + 0.12
            if hit.hp <= 0:
                self.kills += 1
                hit.respawn((self.px, self.py))

    def tick(self):
        now = time.time()
        dt = min(now - self.last, 0.05)
        self.last = now
        self.move_player(dt)
        for bot in self.bots:
            bot.update(dt)

        target = self.find_aim_target() if self.aimbot else None
        if target:
            k = min(1.0, AIM_SMOOTH * dt)
            self.aim[0] += (target.x - self.aim[0]) * k
            self.aim[1] += (target.y - self.aim[1]) * k
        aligned = target and math.hypot(target.x - self.aim[0], target.y - self.aim[1]) < 9
        if now >= self.next_fire and (self.firing or aligned):
            self.shoot(now)

        self.tracers = [t for t in self.tracers if t[4] > now]
        self.draw(now, target)
        self.root.after(16, self.tick)

    # ----- ການແຕ້ມ -----
    def text(self, x, y, s, color=TEXT, size=10, bold=False, anchor="nw", tag="dyn"):
        self.canvas.create_text(x, y, text=s, fill=color, anchor=anchor, tags=tag,
                                font=(self.family, size, "bold" if bold else "normal"))

    def draw_static(self):
        for x in range(0, W, 40):
            self.canvas.create_line(x, 0, x, H, fill=GRID)
        for y in range(0, H, 40):
            self.canvas.create_line(0, y, W, y, fill=GRID)
        for x1, y1, x2, y2 in WALLS:
            self.canvas.create_rectangle(x1, y1, x2, y2, fill=WALL, outline=WALL_EDGE)

    def draw_bot(self, bot, visible, target):
        c = self.canvas
        if visible:
            c.create_oval(bot.x - ENEMY_R, bot.y - ENEMY_R, bot.x + ENEMY_R,
                          bot.y + ENEMY_R, fill=ENEMY, outline="#7f1d1d", width=2, tags="dyn")
            c.create_line(bot.x, bot.y, bot.x + math.cos(bot.angle) * 20,
                          bot.y + math.sin(bot.angle) * 20, fill="#fca5a5", width=3, tags="dyn")
        if not self.wallhack:
            return
        color = ESP_VISIBLE if visible else ESP_HIDDEN
        c.create_line(self.px, self.py, bot.x, bot.y, fill=color, dash=(3, 5), tags="dyn")
        r = ENEMY_R + 7
        if not visible:  # chams: ເຫັນຮ່າງທະລຸກຳແພງ
            c.create_oval(bot.x - ENEMY_R, bot.y - ENEMY_R, bot.x + ENEMY_R,
                          bot.y + ENEMY_R, outline=color, width=2, tags="dyn")
        c.create_rectangle(bot.x - r, bot.y - r, bot.x + r, bot.y + r,
                           outline=color, width=2, tags="dyn")
        c.create_rectangle(bot.x - r, bot.y - r - 8, bot.x - r + 2 * r * max(bot.hp, 0) / 100,
                           bot.y - r - 4, fill=OK, width=0, tags="dyn")
        dist = int(math.hypot(bot.x - self.px, bot.y - self.py) / 10)
        self.text(bot.x, bot.y + r + 2, f"{bot.name} · {dist}m", color, 9, True, "n")

    def draw(self, now, target):
        c = self.canvas
        c.delete("dyn")
        for bot in self.bots:
            visible = has_line_of_sight(self.px, self.py, bot.x, bot.y)
            if visible or self.wallhack:
                self.draw_bot(bot, visible, target)

        for x1, y1, x2, y2, _ in self.tracers:
            c.create_line(x1, y1, x2, y2, fill="#fde68a", width=2, tags="dyn")

        # ຜູ້ຫຼິ້ນ
        ang = math.atan2(self.aim[1] - self.py, self.aim[0] - self.px)
        c.create_oval(self.px - PLAYER_R, self.py - PLAYER_R, self.px + PLAYER_R,
                      self.py + PLAYER_R, fill=PLAYER, outline="#93c5fd", width=2, tags="dyn")
        c.create_line(self.px, self.py, self.px + math.cos(ang) * 22,
                      self.py + math.sin(ang) * 22, fill="#dbeafe", width=3, tags="dyn")

        # Aimbot: ວົງ FOV + ເສັ້ນລັອກເປົ້າ
        ax, ay = self.aim
        if self.aimbot:
            c.create_oval(ax - AIM_FOV, ay - AIM_FOV, ax + AIM_FOV, ay + AIM_FOV,
                          outline=CYAN, dash=(4, 6), tags="dyn")
            if target:
                c.create_line(ax, ay, target.x, target.y, fill=ESP_VISIBLE, width=2, tags="dyn")
                self.text(target.x, target.y - ENEMY_R - 30, "LOCKED", ESP_VISIBLE, 9, True, "s")
        color = "#ffffff" if now > self.flash else ESP_VISIBLE
        for ex, ey in ((-12, 0), (12, 0), (0, -12), (0, 12)):
            c.create_line(ax + ex / 3, ay + ey / 3, ax + ex, ay + ey, fill=color, width=2, tags="dyn")
        self.draw_hud()

    def draw_hud(self):
        c = self.canvas
        c.create_rectangle(16, 16, 206, 82, fill="#0d0d16", outline="#2a2a40", tags="dyn")
        # ໝາຍເຫດ: ຟອນລາວແບບ variable ບໍ່ໃຊ້ຕົວໜາ (ຕົວໜາຈຳລອງຈະເຮັດໃຫ້ສະຫຼະ/ວັນນະຍຸດເພີ້)
        self.text(28, 22, "DOM · ຈຳລອງ", ACCENT, 13)
        self.text(28, 48, f"ຂ້າ: {self.kills}    ຍິງ: {self.shots}", TEXT, 11)

        if self.unlocked:  # ສະແດງເມນູ cheat ສະເພາະຫຼັງ inject ຜ່ານ Loader ແລ້ວ
            x0, y0 = W - 236, 16
            c.create_rectangle(x0, y0, W - 16, y0 + 118, fill="#0d0d16", outline=ACCENT,
                               tags="dyn")
            self.text(x0 + 14, y0 + 8, "CHEAT MENU (SIMULATION)", ACCENT, 9, True)
            for i, (key, name, on) in enumerate((("F1", "Wallhack", self.wallhack),
                                                 ("F2", "Aimbot", self.aimbot))):
                y = y0 + 36 + i * 28
                self.text(x0 + 14, y, f"[{key}] {name}", TEXT, 11, True)
                self.text(W - 30, y, "ON" if on else "OFF", OK if on else OFF, 11, True, "ne")
            self.text(x0 + 14, y0 + 90, "ESC = ອອກຈາກເກມ", MUTED, 10)
            hint = "WASD = ເຄື່ອນທີ່    ຄລິກຊ້າຍ = ຍິງ    F1 / F2 = ເປີດ-ປິດ cheat"
            self.text(W / 2, 16, "ເກມຈຳລອງເພື່ອການສຶກສາ: ບໍ່ໄດ້ໂກງເກມຈິງ", MUTED, 10, False, "n")
        else:
            hint = "WASD = ເຄື່ອນທີ່    ຄລິກຊ້າຍ = ຍິງ    ESC = ອອກຈາກເກມ"
        self.text(W / 2, H - 34, hint, MUTED, 11, False, "n")


def run_game():
    root = tk.Tk()
    DomGame(root)
    root.update_idletasks()
    x = (root.winfo_screenwidth() - W) // 2
    y = max((root.winfo_screenheight() - H) // 3, 0)
    root.geometry(f"+{x}+{y}")
    root.mainloop()


if __name__ == "__main__":
    run_game()
