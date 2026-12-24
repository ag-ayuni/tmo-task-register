"""Lockout and password complexity as System settings (1.31)."""

import pytest
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.accounts import lockout
from apps.accounts.models import SecuritySettings

from .conftest import PASSWORD


def rules(**kw):
    SecuritySettings.objects.update_or_create(pk=1, defaults=kw)


def fail(n, username="ict.team", ip="10.0.0.1"):
    c = APIClient(REMOTE_ADDR=ip)
    for _ in range(n):
        c.post("/api/auth/login/", {"username": username, "password": "wrong-password"})
    return c


def test_defaults_are_five_attempts_for_24_hours_on_the_account(seeded):
    s = SecuritySettings.current()
    assert (s.lockout_enabled, s.lockout_attempts, s.lockout_minutes, s.lockout_scope) == (True, 5, 1440, "account")
    assert s.password_complexity_enabled is True and s.password_min_length == 12


def test_five_failures_lock_the_account_from_everywhere_for_24_hours(seeded):
    cache.clear()
    fail(5, ip="10.0.0.1")
    r = APIClient(REMOTE_ADDR="10.0.0.2").post("/api/auth/login/", {"username": "ict.team", "password": PASSWORD})
    assert r.status_code == 429 and "for 24 hours" in r.json()["detail"] and "administrator" in r.json()["detail"]
    assert lockout.locked_until("ict.team") > 0


def test_until_an_administrator_unlocks(seeded, client_for):
    cache.clear()
    rules(lockout_minutes=0)
    fail(5)
    r = APIClient().post("/api/auth/login/", {"username": "ict.team", "password": PASSWORD})
    assert r.status_code == 429 and "until an administrator unlocks" in r.json()["detail"]
    admin = client_for("admin")
    from django.contrib.auth import get_user_model

    uid = get_user_model().objects.get(username="ict.team").pk
    row = admin.get(f"/api/auth/users/{uid}/").json()
    assert row["locked"] is True and row["locked_until"] == "admin"
    assert admin.post(f"/api/auth/users/{uid}/unlock/").json()["locked"] is False
    assert APIClient().post("/api/auth/login/", {"username": "ict.team", "password": PASSWORD}).status_code == 200


def test_address_scope_locks_only_that_address(seeded):
    cache.clear()
    rules(lockout_scope="address")
    fail(5, ip="10.0.0.1")
    assert (
        APIClient(REMOTE_ADDR="10.0.0.1")
        .post("/api/auth/login/", {"username": "ict.team", "password": PASSWORD})
        .status_code
        == 429
    )
    assert (
        APIClient(REMOTE_ADDR="10.0.0.9")
        .post("/api/auth/login/", {"username": "ict.team", "password": PASSWORD})
        .status_code
        == 200
    )


def test_switched_off_nothing_locks_and_the_count_is_configurable(seeded):
    cache.clear()
    rules(lockout_enabled=False)
    fail(8)
    assert APIClient().post("/api/auth/login/", {"username": "ict.team", "password": PASSWORD}).status_code == 200
    rules(lockout_enabled=True, lockout_attempts=3)
    cache.clear()
    fail(3)
    assert APIClient().post("/api/auth/login/", {"username": "ict.team", "password": PASSWORD}).status_code == 429


def test_settings_page_saves_the_rules_and_checks_their_range(client_for):
    admin = client_for("admin")
    r = admin.patch(
        "/api/auth/settings/",
        {"lockout_attempts": 10, "lockout_minutes": 60, "lockout_scope": "address"},
        format="json",
    )
    assert r.status_code == 200 and r.json()["lockout_attempts"] == 10 and r.json()["lockout_scope"] == "address"
    assert admin.patch("/api/auth/settings/", {"lockout_attempts": 1}, format="json").status_code == 400
    assert admin.patch("/api/auth/settings/", {"lockout_scope": "planet"}, format="json").status_code == 400


def test_complexity_rule(seeded):
    with pytest.raises(ValidationError) as e:
        validate_password("onlylowercase123!")
    assert "upper-case" in str(e.value)
    with pytest.raises(ValidationError):
        validate_password("NoDigitsHere!!x")
    with pytest.raises(ValidationError):
        validate_password("NoSpecial12345x")
    validate_password("Desert#Gold2027")
    rules(password_complexity_enabled=False)
    validate_password("plainbutlongenough")


def test_a_temporary_password_meets_every_rule(seeded):
    from apps.accounts.users import temp_password

    for _ in range(20):
        validate_password(temp_password())
