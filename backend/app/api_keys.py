import hashlib
import os
import secrets

API_KEY_PREFIX = "stiq_"


def api_key_pepper() -> str:
    return os.getenv("API_KEY_PEPPER") or os.getenv(
        "JWT_SECRET", "dev-change-me-in-production"
    )


def generate_api_key_plaintext() -> str:
    return API_KEY_PREFIX + secrets.token_urlsafe(48)


def hash_api_key(plaintext: str) -> str:
    material = f"{api_key_pepper()}\0{plaintext}".encode()
    return hashlib.sha256(material).hexdigest()


def api_key_display_prefix(plaintext: str) -> str:
    """Short prefix for lists (never enough to authenticate)."""
    return plaintext[:16] + "…"
