import base64
import hashlib
from passlib.context import CryptContext
from cryptography.fernet import Fernet
from app.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def _get_fernet() -> Fernet:
    key_bytes = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key_bytes))


def encrypt_secret(plain: str | None) -> str | None:
    if not plain:
        return None
    try:
        f = _get_fernet()
        return f.encrypt(plain.encode()).decode()
    except Exception:
        return plain


def decrypt_secret(cipher_text: str | None) -> str | None:
    if not cipher_text:
        return None
    try:
        f = _get_fernet()
        return f.decrypt(cipher_text.encode()).decode()
    except Exception:
        return cipher_text
