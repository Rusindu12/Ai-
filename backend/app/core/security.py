from __future__ import annotations

import base64
import hashlib
import hmac
import io
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import bcrypt
import jwt
import pyotp
import qrcode
from cryptography.fernet import Fernet

from app.core.config import settings

FORBIDDEN_PAYMENT_KEYS = {
    "card_number",
    "cardnumber",
    "pan",
    "raw_card",
    "cvv",
    "cvc",
    "cvv2",
    "card_pin",
    "pin",
    "security_code",
}

PAN_DIGIT_REGEX = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except Exception:
        return False


def validate_password_strength(password: str, require_admin_grade: bool = False) -> Optional[str]:
    min_len = 12 if require_admin_grade else 8
    if len(password) < min_len:
        return f"Password must be at least {min_len} characters long."
    if not re.search(r"[A-Z]", password):
        return "Password must include at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must include at least one lowercase letter."
    if not re.search(r"\d", password):
        return "Password must include at least one number."
    if require_admin_grade and not re.search(r"[^A-Za-z0-9]", password):
        return "Admin password must include at least one special symbol."
    return None


def create_jwt_token(
    subject: str,
    role: str,
    token_type: str = "access",
    expires_delta: Optional[timedelta] = None,
    extra_claims: Optional[Dict[str, Any]] = None,
) -> str:
    now = datetime.now(timezone.utc)
    if expires_delta is None:
        if token_type == "refresh":
            expires_delta = timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
        elif token_type == "mfa_challenge":
            expires_delta = timedelta(minutes=10)
        else:
            expires_delta = timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)

    payload: Dict[str, Any] = {
        "sub": str(subject),
        "role": role,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")


def decode_jwt_token(token: str, expected_type: Optional[str] = "access") -> Dict[str, Any]:
    payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=["HS256"])
    if expected_type and payload.get("type") != expected_type:
        raise ValueError(f"Invalid token type: expected {expected_type}")
    return payload


def _fernet() -> Fernet:
    return Fernet(settings.fernet_key)


def encrypt_secret(plain_text: str) -> str:
    return _fernet().encrypt(plain_text.encode("utf-8")).decode("utf-8")


def decrypt_secret(cipher_text: str) -> str:
    return _fernet().decrypt(cipher_text.encode("utf-8")).decode("utf-8")


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def get_totp_provisioning_uri(secret: str, email: str) -> str:
    totp = pyotp.TOTP(secret)
    return totp.provisioning_uri(name=email, issuer_name="NOVA AI Admin")


def generate_totp_qr_base64(provisioning_uri: str) -> str:
    qr = qrcode.QRCode(version=1, box_size=6, border=2)
    qr.add_data(provisioning_uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def verify_totp_code(secret: str, code: str) -> bool:
    if not secret or not code:
        return False
    clean_code = re.sub(r"\s+", "", str(code))
    totp = pyotp.TOTP(secret)
    return bool(totp.verify(clean_code, valid_window=1))


def verify_bootstrap_code(submitted_code: str) -> bool:
    expected = settings.ADMIN_BOOTSTRAP_CODE
    if not expected or not submitted_code:
        return False
    return hmac.compare_digest(
        submitted_code.strip().encode("utf-8"),
        expected.strip().encode("utf-8"),
    )


def compute_hmac_sha256(secret: str, message: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def _passes_luhn(digits: str) -> bool:
    if len(digits) < 13 or len(digits) > 19 or not digits.isdigit():
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def detect_forbidden_card_data(payload: Any) -> Optional[str]:
    """Recursively scans incoming payment/API data to guarantee zero raw card/CVV/PIN storage."""
    if isinstance(payload, dict):
        for k, v in payload.items():
            norm_key = str(k).strip().lower()
            if norm_key in FORBIDDEN_PAYMENT_KEYS:
                return f"Forbidden raw payment credential field '{k}' rejected by PCI policy."
            nested = detect_forbidden_card_data(v)
            if nested:
                return nested
    elif isinstance(payload, list):
        for item in payload:
            nested = detect_forbidden_card_data(item)
            if nested:
                return nested
    elif isinstance(payload, str):
        for match in PAN_DIGIT_REGEX.findall(payload):
            digits = re.sub(r"\D", "", match)
            if _passes_luhn(digits):
                return "Raw card number (PAN) detected and rejected by PCI policy."
    return None
