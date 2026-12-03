"""1.34.4: the administrator password from the server settings: any value works, a weak one is replaced
by a strong one at the next sign-in, a new value is applied at the next start, the same one is not."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts import lockout
from apps.accounts.models import AccountSecurity

STRONG = "Recover#Admin2027x"


def sign_in(password, username="admin"):
    c = APIClient()
    return c, c.post("/api/auth/login/", {"username": username, "password": password})


def must_change(username="admin") -> bool:
    return AccountSecurity.of(get_user_model().objects.get(username=username)).must_change_password


def test_demo_user_password_123_signs_in_then_a_strong_password_is_required(seeded, monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.setenv("DEMO_USER_PASSWORD", "123")
    call_command("create_admin")
    c, r = sign_in("123")
    assert r.status_code == 200 and must_change()
    assert c.get("/api/tasks/").json()["code"] == "password_change_required"
    weak = c.post("/api/auth/password/", {"current_password": "123", "new_password": "1234"})
    assert weak.status_code == 400  # the new password must meet the rules
    assert c.post("/api/auth/password/", {"current_password": "123", "new_password": STRONG}).status_code == 204
    assert c.get("/api/tasks/").status_code == 200 and not must_change()


def test_a_new_value_is_applied_and_unlocks_the_same_value_is_not(seeded, monkeypatch):
    User = get_user_model()
    admin = User.objects.get(username="admin")
    admin.is_active = False
    admin.save()
    admin.groups.remove(Group.objects.get(name="Admin"))
    for _ in range(6):
        lockout.register_failure("admin", "127.0.0.1")

    monkeypatch.setenv("ADMIN_PASSWORD", STRONG)
    call_command("create_admin")
    admin.refresh_from_db()
    assert admin.is_active and admin.groups.filter(name="Admin").exists() and lockout.locked_until("admin") is None
    c, r = sign_in(STRONG)
    assert r.status_code == 200 and not must_change()  # a strong password needs no change

    # The person chooses another password in the application; a restart with the same setting keeps it.
    mine = "Chosen#InApp2027x"
    assert c.post("/api/auth/password/", {"current_password": STRONG, "new_password": mine}).status_code == 204
    call_command("create_admin")
    assert sign_in(mine)[1].status_code == 200

    # A new value in the settings is applied at the next start.
    monkeypatch.setenv("ADMIN_PASSWORD", "abc")
    call_command("create_admin")
    assert sign_in("abc")[1].status_code == 200 and must_change()


def test_reset_applies_the_same_value_again(seeded, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", STRONG)
    call_command("create_admin")
    c, _ = sign_in(STRONG)
    c.post("/api/auth/password/", {"current_password": STRONG, "new_password": "Chosen#InApp2027x"})
    monkeypatch.setenv("ADMIN_RESET", "true")
    call_command("create_admin")
    assert sign_in(STRONG)[1].status_code == 200


def test_admin_password_wins_over_demo_password_and_creates_a_missing_account(db, monkeypatch):
    call_command("setup_roles", verbosity=0)
    monkeypatch.setenv("ADMIN_USERNAME", "it.admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "admin1")
    monkeypatch.setenv("DEMO_USER_PASSWORD", "demo1")
    call_command("create_admin")
    assert sign_in("admin1", "it.admin")[1].status_code == 200
    assert sign_in("demo1", "it.admin")[1].status_code != 200
    assert must_change("it.admin")
    sec = AccountSecurity.of(get_user_model().objects.get(username="it.admin"))
    assert sec.env_password_digest and "admin1" not in sec.env_password_digest
