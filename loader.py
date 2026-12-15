"""DOM Loader: ເຂົ້າສູ່ລະບົບ -> ກວດໃບອະນຸຍາດ -> ໂຫຼດ/ກວດໄຟລ໌ເກມ -> inject (ຈຳລອງ) -> ເປີດເກມ DOM"""
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path
from tkinter import messagebox

import ui
from security import hash_password

HERE = Path(__file__).parent
GAME_FILE = "dom.py"
REQUIRED_DB_KEYS = (
    "username",
    "salt",
    "password_hash",
    "license_key",
    "expires",
    "sha256",
)


def parse_drive_file_id(value):
    """ດຶງສະເພາະ File ID ຈາກລິ້ງ Google Drive ຫຼືສົ່ງຄືນຄ່າເດີມຖ້າເປັນ ID ຢູ່ແລ້ວ"""
    value = (value or "").strip()
    if not value:
        return ""
    match = re.search(r"/d/([a-zA-Z0-9_-]+)|[?&]id=([a-zA-Z0-9_-]+)", value)
    return (match.group(1) or match.group(2)) if match else value


def load_database(path=None):
    """ອ່ານ ແລະກວດໂຄງສ້າງພື້ນຖານຂອງ database.json"""
    db_path = Path(path) if path else HERE / "database.json"
    try:
        raw = db_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise FileNotFoundError("ບໍ່ພົບ database.json ກະລຸນາແລ່ນ admin.py ກ່ອນ") from exc
    try:
        db = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("ໄຟລ໌ database.json ເສຍຫາຍ (ຮູບແບບ JSON ບໍ່ຖືກຕ້ອງ)") from exc
    if not isinstance(db, dict):
        raise ValueError("ໄຟລ໌ database.json ບໍ່ຖືກຕ້ອງ")
    missing = [key for key in REQUIRED_DB_KEYS if key not in db]
    if missing:
        raise ValueError(f"ໄຟລ໌ database.json ຂາດຂໍ້ມູນ: {', '.join(missing)}")
    return db


def check_login(db, username, password, license_key):
    """ສົ່ງຄືນຂໍ້ຄວາມຜິດພາດ ຫຼື None ຖ້າຜ່ານທຸກເງື່ອນໄຂ"""
    try:
        iterations = int(db.get("iterations", 100_000))
        if iterations <= 0:
            raise ValueError("iterations must be positive")
        expected_hash = hash_password(password, str(db["salt"]), iterations)
        expires = date.fromisoformat(str(db["expires"]))
    except (TypeError, ValueError) as exc:
        raise ValueError("ຂໍ້ມູນໃນ database.json ບໍ່ຖືກຕ້ອງ ກະລຸນາແລ່ນ admin.py ໃໝ່") from exc

    password_ok = hmac.compare_digest(expected_hash, str(db["password_hash"]).lower())
    username_ok = hmac.compare_digest(username, str(db["username"]))
    if not username_ok or not password_ok:
        return "ຊື່ຜູ້ໃຊ້ ຫຼື ລະຫັດຜ່ານບໍ່ຖືກຕ້ອງ"
    if not hmac.compare_digest(license_key, str(db["license_key"])):
        return "ລະຫັດໃບອະນຸຍາດບໍ່ຖືກຕ້ອງ"
    if date.today() > expires:
        return "ໃບອະນຸຍາດໝົດອາຍຸແລ້ວ"
    return None


def fetch_game(db):
    """ດາວໂຫຼດເກມຈາກ Google Drive (ຫຼືໄຟລ໌ໃນເຄື່ອງ) ແລະກວດວ່າໄຟລ໌ບໍ່ຖືກແກ້ໄຂ"""
    file_id = parse_drive_file_id(db.get("file_id", ""))
    if file_id:
        encoded_id = urllib.parse.quote(file_id, safe="")
        url = f"https://drive.google.com/uc?export=download&id={encoded_id}"
        with urllib.request.urlopen(url, timeout=15) as response:
            code = response.read()
        if code.lstrip().startswith((b"<!DOCTYPE", b"<html", b"<HTML")):
            raise ValueError(
                "ດາວໂຫຼດໄດ້ໜ້າເວັບແທນໄຟລ໌ເກມ (ກວດການແບ່ງປັນ Google Drive ເປັນ 'ທຸກຄົນທີ່ມີລິ້ງ')"
            )
    else:  # ໂໝດທົດສອບ: ຍັງບໍ່ໄດ້ໃສ່ FILE_ID
        code = (HERE / GAME_FILE).read_bytes()

    actual_hash = hashlib.sha256(code).hexdigest()
    expected_hash = str(db["sha256"]).strip().lower()
    if not hmac.compare_digest(actual_hash, expected_hash):
        raise ValueError("ໄຟລ໌ບໍ່ກົງກັບຕົ້ນສະບັບ (ກວດການແບ່ງປັນໄຟລ໌ ຫຼື ແລ່ນ admin.py ໃໝ່)")

    with tempfile.NamedTemporaryFile(
        mode="wb", prefix="dom_payload_", suffix=".py", delete=False
    ) as tmp:
        tmp.write(code)
        return Path(tmp.name)


class LoaderApp:
    WIDTH, HEIGHT = 780, 560

    def __init__(self, root):
        self.root = root
        self.busy = False
        self.proc = None
        self.game_path = None
        self.fetch_state = {"done": False, "path": None, "error": None}

        ui.register_fonts()
        self.family = ui.pick_family(root)

        root.title("DOM Loader")
        root.configure(bg=ui.BG)
        root.resizable(False, False)
        self._build_sidebar()
        self._build_main()

        root.bind("<Return>", self.on_login)
        self.user_entry.focus()
        self._center()

    # ----- ສ້າງໜ້າຕາ -----
    def font(self, size, bold=False):
        return (self.family, size, "bold" if bold else "normal")

    def _center(self):
        self.root.update_idletasks()
        w, h = self.WIDTH, self.HEIGHT
        x = (self.root.winfo_screenwidth() - w) // 2
        y = (self.root.winfo_screenheight() - h) // 3
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _build_sidebar(self):
        side = tk.Frame(self.root, bg=ui.SIDEBAR, width=210)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        tk.Label(side, text="DOM", font=(self.family, 34, "bold"),
                 bg=ui.SIDEBAR, fg=ui.ACCENT).pack(pady=(34, 0))
        tk.Label(side, text="L  O  A  D  E  R", font=self.font(9, True),
                 bg=ui.SIDEBAR, fg=ui.CYAN).pack()

        tk.Frame(side, bg=ui.BORDER, height=1).pack(fill="x", padx=24, pady=22)

        card = tk.Frame(side, bg=ui.CARD, padx=14, pady=12,
                        highlightbackground=ui.BORDER, highlightthickness=1)
        card.pack(fill="x", padx=18)
        tk.Label(card, text="🎯  DOM", font=self.font(13, True), bg=ui.CARD,
                 fg=ui.TEXT, anchor="w").pack(fill="x")
        tk.Label(card, text="ໂໝດຈຳລອງ (DEMO)", font=self.font(10), bg=ui.CARD,
                 fg=ui.MUTED, anchor="w", pady=2).pack(fill="x", pady=(0, 8))
        for feature in ("Wallhack ESP", "Aimbot + FOV", "Triggerbot"):
            tk.Label(card, text=f"✔  {feature}", font=self.font(10), bg=ui.CARD,
                     fg=ui.SUCCESS, anchor="w").pack(fill="x")

        tk.Label(side, text="● ONLINE", font=self.font(10, True), bg=ui.SIDEBAR,
                 fg=ui.SUCCESS).pack(side="bottom", pady=(0, 22))
        tk.Label(side, text="v2.0 · SIMULATION", font=self.font(9), bg=ui.SIDEBAR,
                 fg=ui.MUTED).pack(side="bottom")

    def _build_main(self):
        main = tk.Frame(self.root, bg=ui.BG, padx=34, pady=26)
        main.pack(side="left", fill="both", expand=True)
        self.main = main

        # ຫ້າມໃຊ້ຕົວໜາກັບຂໍ້ຄວາມລາວ: ຟອນ variable ຖືກຈຳລອງຕົວໜາ ເຮັດໃຫ້ສະຫຼະ/ວັນນະຍຸດເພີ້
        tk.Label(main, text="ເຂົ້າສູ່ລະບົບ", font=self.font(22), bg=ui.BG,
                 fg=ui.TEXT, anchor="w", pady=4).pack(fill="x")
        tk.Label(main, text="ປ້ອນຂໍ້ມູນເພື່ອເປີດໃຊ້ງານ cheat ຈຳລອງໃນເກມ DOM",
                 font=self.font(11), bg=ui.BG, fg=ui.MUTED, anchor="w",
                 pady=2).pack(fill="x", pady=(0, 6))

        self.user_entry = self._add_field("ຊື່ຜູ້ໃຊ້")
        self.pass_entry = self._add_field("ລະຫັດຜ່ານ", show="●")
        self.key_entry = self._add_field("ລະຫັດໃບອະນຸຍາດ")

        toggles = tk.Frame(main, bg=ui.BG)
        toggles.pack(fill="x", pady=(14, 0))
        self.wallhack_var = tk.BooleanVar(value=True)
        self.aimbot_var = tk.BooleanVar(value=True)
        for text, var in (("Wallhack", self.wallhack_var), ("Aimbot", self.aimbot_var)):
            tk.Checkbutton(
                toggles, text=text, variable=var, font=self.font(11, True),
                bg=ui.BG, fg=ui.TEXT, selectcolor=ui.FIELD, activebackground=ui.BG,
                activeforeground=ui.ACCENT, highlightthickness=0, bd=0, cursor="hand2",
            ).pack(side="left", padx=(0, 22))

        self.login_btn = tk.Button(
            main, text="ເຂົ້າສູ່ລະບົບ & INJECT", command=self.on_login,
            font=self.font(13), bg=ui.ACCENT, fg="#0b0614",
            activebackground=ui.ACCENT_HOVER, activeforeground="#0b0614",
            relief="flat", bd=0, cursor="hand2", pady=12,
        )
        self.login_btn.pack(fill="x", pady=(16, 10))
        self.login_btn.bind("<Enter>", lambda e: self._hover(True))
        self.login_btn.bind("<Leave>", lambda e: self._hover(False))

        self.progress = tk.Canvas(main, height=6, bg=ui.FIELD, highlightthickness=0)
        self.progress.pack(fill="x")
        self.bar = self.progress.create_rectangle(0, 0, 0, 6, fill=ui.ACCENT, width=0)

        self.log_box = tk.Text(
            main, height=7, bg=ui.FIELD, fg=ui.MUTED, font=self.font(11), relief="flat",
            bd=0, padx=10, pady=8, highlightthickness=1, highlightbackground=ui.BORDER,
            state="disabled", wrap="word",
        )
        self.log_box.pack(fill="both", expand=True, pady=(10, 0))
        for tag, color in (("ok", ui.SUCCESS), ("err", ui.ERROR), ("info", ui.MUTED),
                           ("hl", ui.CYAN)):
            self.log_box.tag_config(tag, foreground=color)
        self.log("[i] ພ້ອມໃຊ້ງານ ກະລຸນາເຂົ້າສູ່ລະບົບ", "info")

    def _add_field(self, label, **options):
        tk.Label(self.main, text=label, anchor="w", font=self.font(11), bg=ui.BG,
                 fg=ui.MUTED, pady=2).pack(fill="x", pady=(8, 2))
        entry = tk.Entry(
            self.main, font=self.font(12), bg=ui.FIELD, fg=ui.TEXT,
            insertbackground=ui.TEXT, relief="flat", bd=0, highlightthickness=1,
            highlightbackground=ui.BORDER, highlightcolor=ui.ACCENT, **options,
        )
        entry.pack(fill="x", ipady=7)
        return entry

    def _hover(self, inside):
        if self.login_btn["state"] == "normal":
            self.login_btn.config(bg=ui.ACCENT_HOVER if inside else ui.ACCENT)

    # ----- ເຄື່ອງມືສະແດງຜົນ -----
    def log(self, text, tag="info"):
        self.log_box.config(state="normal")
        self.log_box.insert("end", text + "\n", tag)
        self.log_box.see("end")
        self.log_box.config(state="disabled")

    def clear_log(self):
        self.log_box.config(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.config(state="disabled")

    def set_progress(self, percent):
        width = self.progress.winfo_width()
        self.progress.coords(self.bar, 0, 0, width * percent / 100, 6)

    def reset_ui(self):
        self.busy = False
        self.login_btn.config(state="normal", bg=ui.ACCENT, text="ເຂົ້າສູ່ລະບົບ & INJECT")

    # ----- ຂັ້ນຕອນ login -> inject -> ເປີດເກມ -----
    def on_login(self, event=None):
        if self.busy:
            return
        self.clear_log()
        self.set_progress(0)
        try:
            db = load_database()
            error = check_login(
                db,
                self.user_entry.get().strip(),
                self.pass_entry.get(),
                self.key_entry.get().strip(),
            )
        except FileNotFoundError as exc:
            messagebox.showerror("ຜິດພາດ", str(exc))
            return
        except (OSError, ValueError) as exc:
            self.log(f"[x] {exc}", "err")
            return
        if error:
            self.log(f"[x] {error}", "err")
            return

        self.busy = True
        self.login_btn.config(state="disabled", bg=ui.BORDER, text="ກຳລັງ INJECT...")
        self.fetch_state = {"done": False, "path": None, "error": None}
        threading.Thread(target=self._fetch_worker, args=(db,), daemon=True).start()

        self.cheats = [name for name, var in (("wallhack", self.wallhack_var),
                                              ("aimbot", self.aimbot_var)) if var.get()]
        self.steps = [
            ("[+] ກວດສອບໃບອະນຸຍາດ ... ສຳເລັດ", "ok", 15),
            ("[+] ເຊື່ອມຕໍ່ເຊີບເວີ ... ສຳເລັດ", "ok", 30),
            ("[+] ກວດ SHA-256 ຂອງໄຟລ໌ເກມ ...", "info", 50),
        ]
        if "wallhack" in self.cheats:
            self.steps.append(("[+] ໂຫຼດໂມດູນ Wallhack ... OK", "hl", 65))
        if "aimbot" in self.cheats:
            self.steps.append(("[+] ໂຫຼດໂມດູນ Aimbot ... OK", "hl", 80))
        self.steps.append(("[+] ກຳລັງ inject ເຂົ້າ DOM (ຈຳລອງ) ...", "info", 95))
        self.step_index = 0
        self.root.after(250, self._run_step)

    def _fetch_worker(self, db):
        try:
            self.fetch_state["path"] = fetch_game(db)
        except (OSError, ValueError) as exc:
            self.fetch_state["error"] = exc
        self.fetch_state["done"] = True

    def _run_step(self):
        if self.step_index < len(self.steps):
            text, tag, percent = self.steps[self.step_index]
            self.log(text, tag)
            self.set_progress(percent)
            self.step_index += 1
            self.root.after(420, self._run_step)
        else:
            self._wait_for_fetch()

    def _wait_for_fetch(self):
        state = self.fetch_state
        if not state["done"]:
            self.root.after(150, self._wait_for_fetch)
            return
        if state["error"] is not None:
            self.log(f"[x] ໂຫຼດບໍ່ສຳເລັດ: {state['error']}", "err")
            self.set_progress(0)
            self.reset_ui()
            return
        self._launch(state["path"])

    def _launch(self, game_path):
        env = ui.font_dir_env()
        env["DOM_LICENSED"] = "1"
        env["DOM_CHEATS"] = ",".join(self.cheats)
        try:
            self.proc = subprocess.Popen([sys.executable, str(game_path)], env=env)
        except OSError as exc:
            game_path.unlink(missing_ok=True)
            self.log(f"[x] ເປີດເກມບໍ່ສຳເລັດ: {exc}", "err")
            self.reset_ui()
            return
        self.game_path = game_path
        self.set_progress(100)
        self.log("[✓] ສຳເລັດ! ກຳລັງເປີດເກມ DOM ...", "ok")
        self.root.after(700, self.root.withdraw)
        self.root.after(1000, self._poll_game)

    def _poll_game(self):
        if self.proc is not None and self.proc.poll() is None:
            self.root.after(500, self._poll_game)
            return
        try:
            if self.game_path:
                self.game_path.unlink(missing_ok=True)
        except OSError:
            pass
        self.game_path = self.proc = None
        self.root.deiconify()
        self.log("[i] ເກມຖືກປິດແລ້ວ ສາມາດ inject ໃໝ່ໄດ້", "info")
        self.set_progress(0)
        self.reset_ui()


def main():
    root = tk.Tk()
    LoaderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

