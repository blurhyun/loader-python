"""ຟັງຊັນທີ່ໃຊ້ຮ່ວມກັນລະຫວ່າງ admin.py ແລະ loader.py"""
import hashlib

PBKDF2_ITERATIONS = 600_000


def hash_password(password, salt, iterations=PBKDF2_ITERATIONS):
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        iterations,
    ).hex()
