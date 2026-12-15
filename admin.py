"""ຝັ່ງຜູ້ດູແລ: ແລ່ນກ່ອນ 1 ຄັ້ງ ເພື່ອສ້າງ database.json"""
import hashlib
import json
import os
import re
from datetime import date, timedelta
from pathlib import Path

from security import PBKDF2_ITERATIONS, hash_password

# ---------- ແກ້ຄ່າຕຣົງນີ້ ----------
USERNAME = "inthon"
PASSWORD = "1234"
LICENSE_KEY = "1234"
VALID_DAYS = 30
FILE_ID = ""  # ID ຫຼືລິ້ງແບ່ງປັນໄຟລ໌ dom.py ເທິງ Google Drive (ປ່ອຍວ່າງ = ໃຊ້ໄຟລ໌ໃນເຄື່ອງ)
# ---------------------------------

HERE = Path(__file__).parent


def extract_file_id(value):
    """ດຶງສະເພາະ File ID ຈາກລິ້ງ Google Drive ຫຼືສົ່ງຄືນຄ່າເດີມຖ້າເປັນ ID ຢູ່ແລ້ວ"""
    value = (value or "").strip()
    if not value:
        return ""
    match = re.search(r"/d/([a-zA-Z0-9_-]+)|[?&]id=([a-zA-Z0-9_-]+)", value)
    return (match.group(1) or match.group(2)) if match else value


def create_database():
    game_path = HERE / "dom.py"
    if not game_path.exists():
        raise FileNotFoundError(f"ບໍ່ພົບໄຟລ໌ເກມ: {game_path}")

    salt = os.urandom(16).hex()
    database = {
        "username": USERNAME,
        "salt": salt,
        "iterations": PBKDF2_ITERATIONS,
        "password_hash": hash_password(PASSWORD, salt, PBKDF2_ITERATIONS),
        "license_key": LICENSE_KEY,
        "expires": (date.today() + timedelta(days=VALID_DAYS)).isoformat(),
        "file_id": extract_file_id(FILE_ID),
        "sha256": hashlib.sha256(game_path.read_bytes()).hexdigest(),
    }
    (HERE / "database.json").write_text(
        json.dumps(database, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return database


if __name__ == "__main__":
    db = create_database()
    print("ສ້າງ database.json ແລ້ວ")
    print("ຊື່ຜູ້ໃຊ້:", db["username"])
    print("ວັນໝົດອາຍຸ:", db["expires"])

