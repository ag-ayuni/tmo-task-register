"""
Initial passwords from the server settings (1.36).

INITIAL_USER_PASSWORD (or, when empty, DEMO_USER_PASSWORD) is the first password of every account that has
not signed in yet, or has no password at all. Any value is accepted, even 123: an initial password must
always be replaced by the person's own strong password at the first sign-in (the application shows only
the password form until then).

* apply() runs on every start (manage.py apply_initial_passwords): accounts that are active and have
  never signed in (or have no password) get the initial password, unless that same value was applied to
  them already. People who have signed in keep their own passwords.
* A new value in the settings is applied at the next start to everyone who has not signed in yet.
* The administrator account (ADMIN_USERNAME) is left to create_admin, which uses ADMIN_PASSWORD.
* Only a keyed one-way hash of the value is stored (AccountSecurity.env_password_digest).
* A password an administrator sets on User access counts as applied, so a restart does not replace it.
"""

from __future__ import annotations

import hashlib
import hmac
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q


def initial_password() -> str:
    return os.environ.get("INITIAL_USER_PASSWORD") or os.environ.get("DEMO_USER_PASSWORD") or ""


def admin_username() -> str:
    return (os.environ.get("ADMIN_USERNAME") or "admin").strip()


def digest(username: str, password: str) -> str:
    """A keyed one-way hash of a settings password for one account (never the password itself)."""
    return hmac.new(settings.SECRET_KEY.encode(), f"{username}\n{password}".encode(), hashlib.sha256).hexdigest()


def mark_handled(user) -> None:
    """A password set by an administrator: the current initial password does not replace it at a restart."""
    from .models import AccountSecurity

    password = initial_password()
    if password and user.get_username() != admin_username():
        AccountSecurity.objects.filter(user=user).update(env_password_digest=digest(user.get_username(), password))


def set_initial(user, password: str) -> None:
    """Give the account the initial password; it must be changed at the first sign-in."""
    from . import lockout, policy
    from .models import AccountSecurity

    user.set_password(password)
    user.save(update_fields=["password"])
    policy.password_set(user, must_change=True)
    AccountSecurity.objects.filter(user=user).update(env_password_digest=digest(user.get_username(), password))
    lockout.unlock(user.get_username())


def apply(password: str | None = None) -> int:
    """The initial password for every active account that has not signed in yet (or has none)."""
    from .models import AccountSecurity

    password = initial_password() if password is None else password
    if not password:
        return 0
    users = (
        get_user_model()
        .objects.filter(is_active=True)
        .filter(Q(last_login__isnull=True) | Q(password__startswith="!"))  # "!": no usable password  # nosec B106
        .exclude(username=admin_username())
    )
    done = dict(AccountSecurity.objects.filter(user__in=users).values_list("user_id", "env_password_digest"))
    count = 0
    for user in users:
        if done.get(user.pk) != digest(user.get_username(), password):
            set_initial(user, password)
            count += 1
    return count
