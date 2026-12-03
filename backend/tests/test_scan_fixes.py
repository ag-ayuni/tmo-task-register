"""
Fixes for the five medium findings of the Qualys web-application scan of 26 Nov 2026 (1.38.1):
QID 150622 (Django admin sign-in page reachable), 150123 (CSRF cookie without HttpOnly), 150476 (cookies
before consent), 153006 (password form without method="post") and 150112 (password autocomplete).
The last two are in the web app (LoginPage, PasswordDialog, SettingsPage); the browser check covers them.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from .conftest import PASSWORD


def test_no_cookie_before_the_person_signs_in(seeded):
    """Opening the app (the status call the app makes on load) sets no cookie at all (QID 150476)."""
    c = APIClient()
    r = c.get("/api/auth/csrf/")
    assert r.status_code == 200
    assert "csrf_token" not in r.json() and "X-CSRFToken" not in r
    assert not r.cookies, list(r.cookies)


def test_token_on_request_with_an_httponly_cookie(seeded):
    """?token=1 (sent when the sign-in form is submitted) issues the token; its cookie is HttpOnly (QID 150123)."""
    c = APIClient(enforce_csrf_checks=True)
    r = c.get("/api/auth/csrf/?token=1")
    cookie = r.cookies[settings.CSRF_COOKIE_NAME]
    assert cookie["httponly"] is True
    assert r["X-CSRFToken"] and r.json()["csrf_token"]
    ok = c.post("/api/auth/login/", {"username": "ict.team", "password": PASSWORD}, HTTP_X_CSRFTOKEN=r["X-CSRFToken"])
    assert ok.status_code == 200
    # The sign-in renews the token: the new one comes in the header, and the old one no longer works.
    new = ok["X-CSRFToken"]
    assert new
    assert c.post("/api/auth/logout/", HTTP_X_CSRFTOKEN=r["X-CSRFToken"]).status_code == 403
    assert c.post("/api/auth/logout/", HTTP_X_CSRFTOKEN=new).status_code in (200, 204)


def test_signed_in_status_call_hands_back_the_token(seeded):
    """After a page reload the signed-in app gets its token from the status call (no cookie reading)."""
    c = APIClient()
    c.force_login(get_user_model().objects.get(username="ict.team"))
    r = c.get("/api/auth/csrf/")
    assert r.json()["authenticated"] is True and r.json()["csrf_token"] and r["X-CSRFToken"]


def test_django_admin_is_off_by_default(seeded):
    """Out of the box /admin/ is an unknown address (QID 150622)."""
    c = APIClient()
    assert c.get("/admin/").status_code == 404
    assert c.get("/admin/login/?next=/admin/").status_code == 404


def test_system_settings_switch_turns_the_admin_on_and_off(client_for):
    admin = client_for("admin")
    r = admin.get("/api/auth/settings/")
    assert r.data["django_admin_enabled"] is False and r.data["django_admin_forced"] == ""
    assert admin.patch("/api/auth/settings/", {"django_admin_enabled": True}, format="json").status_code == 200
    anon = APIClient()
    assert anon.get("/admin/login/").status_code == 200
    assert admin.patch("/api/auth/settings/", {"django_admin_enabled": False}, format="json").status_code == 200
    assert anon.get("/admin/login/").status_code == 404


def test_only_administrators_switch_the_admin(client_for):
    r = client_for("tmo.officer").patch("/api/auth/settings/", {"django_admin_enabled": True}, format="json")
    assert r.status_code == 403
    assert APIClient().get("/admin/").status_code == 404


def test_server_setting_fixes_the_admin(client_for, settings):
    """DJANGO_ADMIN_ENABLED on the server wins over the switch, and the switch says so."""
    admin = client_for("admin")
    settings.ADMIN_FORCED = False
    assert admin.get("/api/auth/settings/").data["django_admin_forced"] == "off"
    r = admin.patch("/api/auth/settings/", {"django_admin_enabled": True}, format="json")
    assert r.status_code == 400 and "DJANGO_ADMIN_ENABLED" in str(r.data)
    assert APIClient().get("/admin/").status_code == 404
    settings.ADMIN_FORCED = True
    assert APIClient().get("/admin/login/").status_code == 200


def test_server_setting_values():
    """true / false fix the admin site; empty or unset leaves it to the System settings switch."""
    import os
    import subprocess
    import sys

    code = "import django;django.setup();from django.conf import settings;print(settings.ADMIN_FORCED)"
    base = {k: v for k, v in os.environ.items() if k != "DJANGO_ADMIN_ENABLED"}
    base.update(DJANGO_SETTINGS_MODULE="config.settings", DJANGO_DEBUG="0", DJANGO_SECRET_KEY="x" * 50)
    for value, expected in (("", "None"), ("true", "True"), ("false", "False")):
        out = subprocess.run(
            [sys.executable, "-c", code], env={**base, "DJANGO_ADMIN_ENABLED": value}, capture_output=True, text=True,
            check=True,
        )  # fmt: skip
        assert out.stdout.strip() == expected, (value, out.stderr)
