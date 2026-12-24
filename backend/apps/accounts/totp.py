"""
Authenticator app at sign-in (1.30): time-based codes (TOTP, RFC 6238) from Microsoft Authenticator,
Google Authenticator or any compatible app. Free: no message is sent; the phone works the code out itself.

* Switched on in System settings (totp_enabled). Then, after the password (and the email code, when that is
  on too), the sign-in asks for the 6-digit code the app shows.
* A person who has set up an app is always asked for its code, even with that switch off (1.49.1): setting
  up an app is a promise that it protects the account.
* Someone who has no authenticator yet sets it up during that sign-in: a QR code (and the key, to type in)
  is shown, and the first code the app shows confirms it. The key is stored encrypted (Fernet, from the
  secret key), like the SMTP password.
* A signed-in person can set it up or replace it from the account menu; an administrator can reset it on
  User access (a lost phone), and the person sets it up again at the next sign-in.

Codes are 6 digits for 30-second steps, accepted one step early or late (clock drift); a step once used is
refused (replay). MAX_TRIES wrong codes end the pending sign-in, and each counts for the account lockout.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from . import policy

ISSUER = "Al-Ayuni Task Register"
STEP = 30
DIGITS = 6
DRIFT = 1  # steps accepted before and after now
KEY = "app_pending"  # the pending sign-in, in the (still anonymous) session
SETUP_KEY = "app_setup"  # a key being set up by a signed-in person
PENDING_MINUTES = 10
MAX_TRIES = 5


# ---- The codes -----------------------------------------------------------------------------------


def new_secret() -> str:
    """A random 160-bit key, in base32 as authenticator apps expect it."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _code(secret: str, step: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 10**DIGITS:0{DIGITS}d}"


def now_step(at: float | None = None) -> int:
    return int((time.time() if at is None else at) // STEP)


def match(secret: str, code: str, after_step: int = 0, at: float | None = None) -> int | None:
    """The step the code belongs to (within the drift, and later than after_step), else None."""
    code = "".join(ch for ch in str(code or "") if ch.isdigit())
    if len(code) != DIGITS or not secret:
        return None
    here = now_step(at)
    for step in range(here - DRIFT, here + DRIFT + 1):
        if step > after_step and hmac.compare_digest(_code(secret, step), code):
            return step
    return None


def uri(secret: str, account: str) -> str:
    label = quote(f"{ISSUER}:{account}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(ISSUER)}&algorithm=SHA1&digits={DIGITS}&period={STEP}"


def qr(secret: str, account: str) -> str:
    """The QR code to scan, as an SVG data URI (shown as an image; the page allows data: images)."""
    import segno

    return segno.make(uri(secret, account), error="m").svg_data_uri(scale=5, border=2, dark="#0f2a44")


def grouped(secret: str) -> str:
    """The key in groups of four, easier to type into the app by hand."""
    return " ".join(secret[i : i + 4] for i in range(0, len(secret), 4))


def setup_info(secret: str, user) -> dict:
    return {
        "qr": qr(secret, user.get_username()),
        "key": grouped(secret),
        "issuer": ISSUER,
        "account": user.get_username(),
    }


# ---- Accounts ------------------------------------------------------------------------------------


def switched_off_on_server() -> bool:
    """AUTHENTICATOR_APP_ENABLED=false on this server (for local testing, 1.50.5): the app is never asked."""
    return bool(getattr(settings, "AUTHENTICATOR_APP_OFF", False))


def enabled() -> bool:
    return not switched_off_on_server() and policy.fresh().totp_enabled


def required_for(user) -> bool:
    """Whether this person's sign-in asks for the app's code (1.49.1): always once they have set up an app
    (from the account menu or System settings), whether or not the System settings switch is on; and for
    everyone when that switch is on (those without an app set one up at that sign-in)."""
    if switched_off_on_server():
        return False
    return enabled() or has_app(user)


def _security(user):
    from .models import AccountSecurity

    return AccountSecurity.of(user)


def has_app(user) -> bool:
    sec = _security(user)
    return bool(sec.totp_secret_enc and sec.totp_confirmed_at)


def save_app(user, secret: str, step: int) -> None:
    sec = _security(user)
    sec.totp_secret_enc = policy.encrypt(secret)
    sec.totp_confirmed_at = timezone.now()
    sec.totp_last_step = step
    sec.save(update_fields=["totp_secret_enc", "totp_confirmed_at", "totp_last_step"])


def reset_app(user) -> bool:
    """Forget the person's authenticator (a lost phone); True if there was one."""
    sec = _security(user)
    had = bool(sec.totp_secret_enc)
    sec.totp_secret_enc, sec.totp_confirmed_at, sec.totp_last_step = "", None, 0
    sec.save(update_fields=["totp_secret_enc", "totp_confirmed_at", "totp_last_step"])
    return had


def check_user(user, code: str) -> bool:
    """The code of the person's own app, used once."""
    sec = _security(user)
    secret = policy.decrypt(sec.totp_secret_enc)
    step = match(secret, code, sec.totp_last_step)
    if step is None:
        return False
    sec.totp_last_step = step
    sec.save(update_fields=["totp_last_step"])
    return True


# ---- The sign-in step ----------------------------------------------------------------------------


def start(request, user) -> dict:
    """The password was right: ask for the app's code, or set the app up first when the person has none."""
    p = {
        "uid": user.pk,
        "backend": getattr(user, "backend", ""),
        "tries": 0,
        "expires": time.time() + PENDING_MINUTES * 60,
    }
    if has_app(user):
        p["mode"] = "app"
        request.session[KEY] = p
        return {"mfa_required": True, "method": "app"}
    secret = new_secret()
    p.update(mode="enroll", secret=policy.encrypt(secret))
    request.session[KEY] = p
    return {"mfa_required": True, "method": "enroll", **setup_info(secret, user)}


def pending(request) -> dict | None:
    return request.session.get(KEY)


def user_of(p: dict):
    return get_user_model().objects.filter(pk=p["uid"], is_active=True).first()


def check(request, code: str) -> tuple[object | None, str]:
    """('user', 'ok') when the app's code is right (and, when setting up, the app is saved); else (None, reason)."""
    p = pending(request)
    if not p or time.time() > p["expires"]:
        request.session.pop(KEY, None)
        return None, "expired"
    user = user_of(p)
    if user is None:
        request.session.pop(KEY, None)
        return None, "expired"
    if p["mode"] == "enroll":
        secret = policy.decrypt(p.get("secret", ""))
        step = match(secret, code)
        if step is not None:
            save_app(user, secret, step)
    else:
        step = 0 if check_user(user, code) else None
    if step is not None:
        request.session.pop(KEY, None)
        user.backend = p["backend"] or settings.AUTHENTICATION_BACKENDS[0]
        return user, "ok"
    p["tries"] += 1
    if p["tries"] >= MAX_TRIES:
        request.session.pop(KEY, None)
        return None, "too_many"
    request.session[KEY] = p
    return None, "wrong"


# ---- Setting it up while signed in (account menu, System settings) -------------------------------


def begin_setup(request) -> dict:
    secret = new_secret()
    request.session[SETUP_KEY] = {"secret": policy.encrypt(secret), "uid": request.user.pk, "tries": 0}
    return setup_info(secret, request.user)


def finish_setup(request, code: str) -> str:
    """'' when the new app's code is right (the app is saved); else the reason."""
    p = request.session.get(SETUP_KEY)
    if not p or p.get("uid") != request.user.pk:
        return "Start the set-up again."
    secret = policy.decrypt(p["secret"])
    step = match(secret, code)
    if step is None:
        p["tries"] += 1
        if p["tries"] >= MAX_TRIES:
            request.session.pop(SETUP_KEY, None)
            return "Too many wrong codes. Start the set-up again."
        request.session[SETUP_KEY] = p
        return "That code is not right. Enter the code the app shows now (check the phone's time is automatic)."
    save_app(request.user, secret, step)
    request.session.pop(SETUP_KEY, None)
    return ""
