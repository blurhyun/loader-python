"""ຕົວຊ່ວຍດ້ານໜ້າຕາ: ໂຫຼດຟອນ Noto Sans Lao ແລະກຳນົດສີທີ່ໃຊ້ຮ່ວມກັນ"""
import ctypes
import os
import sys
import tkinter.font as tkfont
from pathlib import Path

FONT_FAMILY = "Noto Sans Lao"
FALLBACK_FONTS = ("Leelawadee UI", "Lao UI", "Tahoma")
FONT_DIR = Path(__file__).parent / "fonts"

# ສີໂທນ cheat loader (ມືດ + ມ່ວງນີອອນ)
BG = "#08080d"
SIDEBAR = "#0d0d16"
CARD = "#12121c"
FIELD = "#0a0a12"
BORDER = "#2a2a40"
ACCENT = "#a855f7"
ACCENT_HOVER = "#c084fc"
CYAN = "#22d3ee"
TEXT = "#ecebff"
MUTED = "#8b8aa8"
ERROR = "#ff5d73"
SUCCESS = "#3ddc97"


def register_fonts(font_dir=FONT_DIR):
    """ລົງທະບຽນຟອນຈາກໂຟນເດີ fonts/ ໃຫ້ໃຊ້ໄດ້ສະເພາະໂປຣແກຣມນີ້ (Windows)"""
    if not sys.platform.startswith("win") or not Path(font_dir).is_dir():
        return
    for font_file in Path(font_dir).glob("*.ttf"):
        try:
            ctypes.windll.gdi32.AddFontResourceExW(str(font_file), 0x10, 0)  # FR_PRIVATE
        except (AttributeError, OSError):
            pass


def pick_family(root):
    """ເລືອກ Noto Sans Lao ຖ້າມີ ຖ້າບໍ່ມີໃຊ້ຟອນສຳຮອງທີ່ຮອງຮັບພາສາລາວ"""
    available = set(tkfont.families(root))
    for name in (FONT_FAMILY, *FALLBACK_FONTS):
        if name in available:
            return name
    return "TkDefaultFont"


def font_dir_env():
    """ສົ່ງຕຳແໜ່ງໂຟນເດີຟອນໃຫ້ໂປຣເຊສເກມ"""
    env = dict(os.environ)
    env["DOM_FONT_DIR"] = str(FONT_DIR)
    return env
